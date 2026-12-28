"""Offline synthetic visibility acceptance for trusted project-local zipapps."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

root = Path(__file__).resolve().parents[1]
old, app = (Path(p).resolve(strict=True) for p in sys.argv[1:])
if not __debug__ or not all(p.is_relative_to(root) and p.suffix == ".pyz" for p in (old, app)):
    raise SystemExit("Use trusted local builds and enable assertions")
assert hashlib.sha256(old.read_bytes()).hexdigest() in {
    "a184aee23295af542541ec2988645b9e0e0c67615c7ae88be884eed87753b7d2",
    "77f8241b183740a6f189f6b77a235e95db5a27e968fee5a963a26acfd7bbe575",
    "f98217700c655666668a57874b5f6b22ac5ed2ab51f57bb1a9167aa2def51e72",
}
sys.path.insert(0, str(app))
from kinet import archive, core, synthetic


def cli(binary, *args, fail=False):
    cmd = [sys.executable, "-I", "-S", "-B", str(binary), "archive", *map(str, args)]
    result = subprocess.run(cmd, capture_output=True, timeout=35)
    if fail:
        assert result.returncode == 2 and not result.stdout, result
    else:
        assert result.returncode == 0, result.stderr
    return result.stdout


def snapshot(path):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in path.iterdir()}


with tempfile.TemporaryDirectory(dir=root / ".work", prefix="queue ") as name:
    d = Path(name)
    src, log, queue = d/"trace.json", d/"delivery.json", d/"queue.json"
    base, fresh = d/"old", d/"new"
    r = synthetic.generate(seed=302, sequences=1, seconds=3)
    src.write_text(core.dumps(r), encoding="utf8")
    cli(old, "pack", base, src, "--block-events", 32)
    cli(app, "pack", fresh, src, "--block-events", 32)
    before = snapshot(base)
    assert before == snapshot(fresh)
    args = base, "run1", "S001", "modelA"
    entries = []
    truth = {}
    for p in core.events(r):
        key = p["stream"], p["n"]
        if key[0] == "vision" and p["received_ns"] >= core.NS:
            continue
        t = None if key[0] == "telemetry" else p["received_ns"] + (80 if key[1] % 5 == 0 else 3)*10**6
        if t is not None:
            # Deliver in 20 ms groups, with frequent ties across streams.
            t = ((t + 19_999_999)//20_000_000)*20_000_000
            truth[key] = (t, p)
        entries.append(dict(stream=key[0], n=key[1], predictor_visible_ns=t))
    entries.reverse()
    entries.extend(entries[:7])
    log.write_text(json.dumps(entries), encoding="utf8")
    cli(app, "bind", *args, log, "-o", queue)
    saved = queue.read_bytes()
    q = json.loads(saved)
    assert q == archive.visibility_queue(*args, entries)
    assert len(q["deliveries"]) == len(entries)-7
    cli(app, "bind", *args, log, "-o", queue, fail=True)
    cli(app, "bind", *args, log, "-o", base/"bad", fail=True)
    assert queue.read_bytes() == saved
    keys = sorted(truth, key=lambda k: (truth[k][0], truth[k][1]["received_ns"], *k))
    seen = []
    last = None
    for t in (500_000_000, core.NS, 2*core.NS, 4*core.NS):
        options = [] if last is None else ["--after-ns", last]
        out = cli(app, "predict", *args, queue, "--as-of-ns", t, *options)
        rows = list(map(json.loads, out.splitlines()))
        ref = [k for k in keys if (last is None or truth[k][0] > last) and truth[k][0] <= t]
        assert [(p["stream"], p["n"]) for p in rows] == ref
        assert rows == list(archive.replay_predictor(*args[:3], 0, 2**63-1, queue=q,
                           predictor=args[3], as_of_ns=t, after_ns=last, indexed=False))
        for p, k in zip(rows, ref, strict=True):
            assert p["predictor_visible_ns"] == truth[k][0]
            assert all(p[f] == v for f, v in truth[k][1].items() if f != "flags")
        seen.extend(ref)
        last = t
    assert len(set(seen)) == len(seen) and seen == keys
    player = archive.replay_predictor(*args[:3], 0, 2**63-1, queue=q, predictor=args[3],
                                     as_of_ns=last, cancel=(stop := threading.Event()))
    next(player)
    stop.set()
    assert not list(player)
    for bad in (dict(q, source_id="0"*64), dict(q, predictor="wrong"),
                dict(q, deliveries=entries + [dict(entries[0], predictor_visible_ns=1)])):
        log.write_text(json.dumps(bad), encoding="utf8")
        cli(app, "predict", *args, log, "--as-of-ns", last, fail=True)
    assert snapshot(base) == before and queue.read_bytes() == saved
    assert json.loads(cli(old, "inspect", fresh, "--deep"))["events"] == len(r["events"])
    print(json.dumps(dict(host=sys.platform, build=hashlib.sha256(app.read_bytes()).hexdigest(),
                          recorded=len(r["events"]), unique=len(seen), omitted=len(r["events"])-len(seen),
                          retries=7, windows=4, old_read=True, archive_identical=True)))
