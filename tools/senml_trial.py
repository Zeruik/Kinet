"""Check an installed build using an independent rational arithmetic oracle."""
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PYTHON = [sys.executable, "-I", "-S", "-B", "-X", "utf8"]
TIMING_SHA = "0edc28b27af8c8443f7fdbd812400388f3f64dd3a4f0ab1375814820274e2d54"
OLD_SHA = "a184aee23295af542541ec2988645b9e0e0c67615c7ae88be884eed87753b7d2"


def run(app, *args, reject=False):
    p = subprocess.run([*PYTHON, app, *map(str, args)], capture_output=True, timeout=45)
    if reject:
        assert p.returncode == 2 and not p.stdout, p
    else:
        assert p.returncode == 0, p.stderr
    return p.stdout


def oracle(raw):
    # Only the fields used by this synthetic Pack. No Kinet helpers.
    rows = []
    base = {}
    for obj in json.loads(raw, parse_float=Fraction):
        base.update({k: v for k, v in obj.items() if k.startswith("b")})
        name = base.get("bn", "") + obj["n"]
        t = (base["bt"] + obj["t"])*10**9
        assert t == int(t)
        rows.append((name, obj.get("u", base.get("bu")), int(t), Fraction(obj["v"])))
    return rows


def trial(app, old, d):
    sys.path.insert(0, str(app))
    from kinet import senml
    run(ROOT/"examples/room.py", d/"input")
    src, log = d/"input/room.json", d/"input/timing.json"
    raw, timing = src.read_bytes(), log.read_bytes()
    expected = oracle(raw)
    assert len(expected) == 12 and expected[1][2]-expected[0][2] == 1
    run(old, "inspect", src, reject=True)
    p = senml.loads(raw, timing=timing, expected_timing_sha256=TIMING_SHA)
    assert [(r.name, r.unit, r.capture_ns, Fraction(r.value)) for r in p.readings] == expected
    report = json.loads(run(app, "senml", "inspect", src, "--timing", log))
    assert report["records"] == 12 and report["unknown"] == 2
    assert report["source_sha256"] == hashlib.sha256(raw).hexdigest()
    full = d/"normalized.json"
    run(app, "senml", "export", src, "-o", full)
    assert full.read_bytes() == senml.export(p) and oracle(full.read_bytes()) == expected
    run(app, "senml", "inspect", full, "--timing", log, reject=True)
    run(app, "senml", "export", src, "-o", src, reject=True)
    broken, target = d/"broken.json", d/"no-output"
    broken.write_bytes(raw[:-2])
    run(app, "senml", "export", broken, "-o", target, reject=True)
    assert not target.exists() and broken.read_bytes() == raw[:-2]
    origin = 1735689600000000000
    counts, rows = [], []
    after = None
    for offset in (5, 24, 35, 600):
        cut = origin + 10**6*offset
        dest = d/f"{offset}.jsonl"
        more = [] if after is None else ["--after-ns", after]
        run(app, "senml", "replay", src, "--timing", log, "--timing-sha256", TIMING_SHA, "--as-of-ns", cut, *more, "-o", dest)
        output = list(map(json.loads, dest.read_bytes().splitlines()))
        assert output == list(senml.replay(p, as_of_ns=cut, after_ns=after, expected_timing_sha256=TIMING_SHA))
        for row in output:
            assert (after or 0) < int(row["predictor_visible_ns"]) <= cut
        counts.append(len(output))
        rows.extend(output)
        after = cut
    assert counts == [1, 4, 2, 3]
    assert [(r["name"], r["unit"], int(r["capture_ns"]), Fraction(r["value"])) for r in rows] == [
        expected[i] for i in (0, 1, 2, 5, 6, 4, 3, 10, 8, 11)]
    assert [r["n"] for r in rows] == [7, 10, 10, 12, 12, 11, 11, 21, 14, 22]
    assert [r["value"] for r in rows if r["unit"] == "%RH"] == ["47.25", "47.375"]
    for command in ("replay", "window", "imu"):
        axes = ["--x", "desk:ax", "--y", "desk:ay", "--device", "desk",
                "--frame", "world_xy"] if command == "imu" else []
        for bad in ([], ["--timing-sha256", "0"*64]):
            run(app, "senml", command, src, "--timing", log, "--as-of-ns", cut,
                *bad, *axes, "-o", target, reject=True)
            assert not target.exists()
    trace, archive = d/"imu.json", d/"archive"
    run(app, "senml", "imu", src, "--timing", log, "--timing-sha256", TIMING_SHA, "--as-of-ns", origin+24_000_000,
        "--frame", "world_xy", "--device", "desk", "--x", "desk:ax", "--y", "desk:ay", "-o", trace)
    events = json.loads(trace.read_bytes())["events"]
    assert [e["n"] for e in events] == [10, 12]
    assert [e["source_ns"] for e in events] == [1, 20_000_001]
    assert [e["received_ns"] for e in events] == [2_000_000, 22_000_000]
    assert events[1]["values"] == {"ax": 1.5, "ay": 1.125}
    run(old, "inspect", trace)
    run(app, "archive", "pack", archive, trace)
    assert json.loads(run(old, "archive", "inspect", archive, "--deep"))["events"] == 2
    assert src.read_bytes() == raw and log.read_bytes() == timing
    print(json.dumps(dict(host=sys.platform, build=hashlib.sha256(app.read_bytes()).hexdigest(),
                          source=report["source_sha256"], roundtrip=len(expected), windows=counts,
                          unknown=2, legacy_imu=[10, 12], old_deep_read=True)))


if __name__ == "__main__":
    app, old = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    if not __debug__ or not all(x.is_relative_to(ROOT) and x.suffix == ".pyz" for x in (app, old)):
        raise SystemExit("Use two trusted local builds under this checkout and enable assertions")
    assert hashlib.sha256(old.read_bytes()).hexdigest() == OLD_SHA
    with tempfile.TemporaryDirectory(dir=ROOT/".work", prefix="senml ") as folder:
        trial(app, old, Path(folder))
