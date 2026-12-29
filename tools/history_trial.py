"""Use a separately installed CLI against recovery_trial.py's synthetic archive."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys


def trial(root, application):
    def snapshot():
        return {f: sha256(f.read_bytes()).hexdigest() for f in root.rglob("*") if f.is_file()}

    originals = snapshot()
    busy = root / "recovered.json"
    bad = root / "truncated.json"
    with bad.open("xb") as out:
        out.write(busy.read_bytes()[:-1])

    def cli(operation, *args, label="idle", reject=False):
        catalog = root / (label + ".json")
        tick = json.loads(catalog.read_bytes())["segments"][-1]["as_of_ns"]
        # Isolated generator output only. Real users retain pins independently at seal time.
        run = subprocess.run([sys.executable, "-I", "-S", "-B", application, "clock", operation,
                              root / "archive", "--catalog", catalog, "--catalog-sha256",
                              originals[catalog], "--as-of-ns", str(tick), *args],
                             capture_output=True, timeout=90)
        if reject:
            assert run.returncode != 0
            return
        assert run.returncode == 0, run.stderr
        return json.loads(run.stdout)

    report = cli("inspect", "--candidate", busy)
    assert report["can_resume"] and report["count"] == 8
    assert cli("inspect", "--candidate", bad)["role"] == "unrecognized"
    full, fast, old = (root / name for name in ("full.json", "fast.json", "old.json"))
    cli("recover", "--resume", bad, "--checkpoint", full, reject=True)
    assert not full.exists()
    cli("recover", "--checkpoint", full)
    cli("recover", "--resume", busy, "--checkpoint", fast)
    cli("recover", "--checkpoint", busy, reject=True)
    cli("recover", "--checkpoint", old, label="busy")
    assert old.read_bytes() == busy.read_bytes()
    assert full.read_bytes() == fast.read_bytes()
    assert sha256(full.read_bytes()).hexdigest() == report["checkpoint_sha256"]
    assert originals.items() <= snapshot().items()
    print("installed CLI verified full, suffix, prior cut and original hashes", report)


if __name__ == "__main__":
    trial(*(Path(p).resolve() for p in sys.argv[1:]))
