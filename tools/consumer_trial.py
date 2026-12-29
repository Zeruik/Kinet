"""Crash and retry experiment. Only use a fresh destination and synthetic fixtures."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import subprocess
import sys
from time import monotonic, perf_counter, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import consumer as c
from tools.sequence_trial import run as generate

PY = [sys.executable, "-I", "-S", "-B"]
PINS = [
    "a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf",
    "fe29bc1850f306258110204ccac212ae1654a45f4b4ca07e63c01453de9611b8",
    "48a2c2214e63a374706b811a20e55ee26b921db05462a2b6b39379e410adadec",
    "01b966ae4646059d560548b37981cccde9184d7ee4306baefffe2af1e09054a0",
]
FORK = "c8114b6a5128c4e328e17fd0b18c9cb67520bdedae06a43a178497232f56b932"


def cli(*args, code=0):
    result = subprocess.run([*PY, ROOT / "tools/consumer.py", *map(str, args)],
                            capture_output=True, timeout=45)
    assert result.returncode == code, (result.stdout, result.stderr)
    return json.loads(result.stdout)


def interrupted(root, file, pin, phase):
    marker = root / phase
    with subprocess.Popen([*PY, Path(__file__), "worker", root, file, pin, phase]) as child:
        try:
            until = monotonic() + 40
            while not marker.exists():
                assert child.poll() is None and monotonic() < until
                sleep(.02)
        finally:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=10)
    assert child.returncode != 0


def run(dest, source):
    dest.mkdir()
    if source.is_file():
        fixture = dest / "fixture"
        generate(fixture, source, fixture_only=True)
    else:
        fixture = source
    def snapshot():
        return {f: c.digest(f.read_bytes()) for f in fixture.rglob("*") if f.is_file()}
    originals = snapshot()
    files = [fixture / "base" / f"state-{i}" for i in range(4)]
    root = dest / "store"
    cli("init", root)
    assert cli("verify", root, files[0], PINS[0])["status"] == "verified"
    assert cli("lookup", root, 1, PINS[0])["status"] == "unknown"
    assert cli("apply", root, files[1], PINS[1], code=1)["status"] == "conflict"
    bad = dest / "short"
    bad.write_bytes(files[0].read_bytes()[:-1])
    assert cli("apply", root, bad, PINS[0], code=2)["status"] == "unknown"
    for n, phase in enumerate(("inserted", "before_commit", "after_commit")):
        interrupted(root, files[n], PINS[n], phase)
        status = cli("lookup", root, n+1, PINS[n])["status"]
        assert status == ("saved" if n == 2 else "unknown")
        retry = cli("apply", root, files[n], PINS[n])["status"]
        assert retry == ("duplicate" if n == 2 else "saved")
        print(phase, status, retry, flush=True)
    assert cli("apply", root, fixture / "future/state-1", FORK, code=1)["status"] == "conflict"
    assert cli("lookup", root, 2, FORK, code=1)["status"] == "conflict"
    command = [*PY, ROOT / "tools/consumer.py", "apply", root, files[3], PINS[3]]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as other:
        one = cli("apply", root, files[3], PINS[3])
        two = json.loads(other.communicate(timeout=45)[0])
        assert other.returncode == 0 and {one["status"], two["status"]} == {"saved", "duplicate"}
    assert cli("apply", root, files[0], PINS[0])["status"] == "duplicate"
    results = []
    for i, (file, pin) in enumerate(zip(files, PINS)):
        report = cli("audit", root, file, pin)
        assert report["index"] == i+1
        streams = report["output"]["streams"]
        assert all((v is None) == (i == 2) for v in streams.values())
        results.append(report["output_sha256"])
    with closing(c.connect(root)) as db:
        assert c.head(db)[0] == 4 and db.execute("SELECT count(*) FROM results").fetchone() == (4,)
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    damaged = dest / "damaged"
    damaged.mkdir()
    target = damaged / "results.db"
    shutil.copyfile(root / "results.db", target)
    with target.open("r+b") as f:
        f.truncate(128)
    assert cli("lookup", damaged, 1, PINS[0], code=2)["status"] == "unknown"
    wrong = dest / "wrong"
    wrong.mkdir()
    shutil.copyfile(root / "results.db", wrong / "results.db")
    with closing(c.connect(wrong)) as db:
        db.execute("UPDATE results SET output=?,output_digest=? WHERE idx=1",
                   (b"{}", c.digest(b"{}")))
    # A matching local checksum alone is insufficient. Re-evaluate the trusted checkpoint.
    assert cli("audit", wrong, files[0], PINS[0], code=2)["status"] == "unknown"
    print("audited outputs", results, flush=True)
    timings = {"verify": [], "apply": [], "commit": []}
    for mode in range(2):
        folder = dest / f"pair-{mode}"
        c.init(folder)
        for i, (file, pin) in enumerate(zip(files, PINS)):
            data = file.read_bytes()
            def phase(name):
                if name == "before_commit":
                    stamps.append(perf_counter())
                if name == "after_commit":
                    timings["commit"].append(round((perf_counter()-stamps[-1])*1000, 3))
            stamps = []
            for dry in (True, False):
                start = perf_counter()
                result = c.apply(folder, data, pin, dry=dry, _phase=phase)
                timings["verify" if dry else "apply"].append(round((perf_counter()-start)*1000, 3))
                assert result["output_sha256"] == results[i]
    assert originals == snapshot()
    print("ms incl Node startup except commit", timings)
    print("unchanged", len(originals), "database bytes", (root / "results.db").stat().st_size,
          "3 killed, 4 outputs, concurrent retry suppressed", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "worker":
        _, _, root, file, pin, stop = sys.argv
        def pause(phase):
            if phase == stop:
                (Path(root) / phase).touch(exist_ok=False)
                sleep(90)
        c.apply(Path(root), Path(file).read_bytes(), pin, _phase=pause)
    else:
        run(*(Path(p).resolve() for p in sys.argv[1:]))
