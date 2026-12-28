"""Check saved requests with the installed SDK and CLI after a lost reply."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile
from threading import Event

root = Path(__file__).resolve().parents[1]
app = Path(sys.argv[1]).resolve(strict=True)
if not __debug__ or not app.is_relative_to(root) or app.suffix != ".pyz":
    raise SystemExit("Use an installed local zipapp with assertions enabled")
sys.path.insert(0, str(app))
from kinet import core, inbox, synthetic


def cli(*args, fail=False, discard=False):
    result = subprocess.run([sys.executable, "-I", "-S", "-B", app, *args],
                            stdout=subprocess.DEVNULL if discard else subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=60)
    if fail:
        assert result.returncode == 2 and not result.stdout, result
    else:
        assert result.returncode == 0, result.stderr
    return result.stdout


with tempfile.TemporaryDirectory(dir=root / ".work", prefix="lost reply ") as name:
    work = Path(name)
    box, source, store = work/"inbox", work/"source.json", work/"archive"
    r = synthetic.generate(seed=116, seconds=1, sequences=1)
    source.write_text(core.dumps(r), encoding="utf8")
    original = source.read_bytes()
    cli("archive", "pack", store, source, "--block-events", "32")
    log, queue = work/"times.json", work/"queue.json"
    entries, visible = [], {}
    for p in r["events"]:
        k = p["stream"], p["n"]
        t = None if p["stream"] == "telemetry" else p["received_ns"] + (p["n"] % 5)*18_000_000
        entries.append(dict(stream=k[0], n=k[1], predictor_visible_ns=t))
        if t is not None:
            visible[k] = (t, p)
    assert 0 < len(visible) < len(entries)
    log.write_text(json.dumps(entries), encoding="ascii")
    args = store, "run1", "S001", "model"
    cli("archive", "bind", *args, log, "-o", queue)
    saved = queue.read_bytes()
    head = json.loads(cli("inbox", "init", box))["head"]
    stop = Event()
    after = -1
    seen = set()
    for i, cut in enumerate((250_000_000, 500_000_000, 2_000_000_000)):
        options = [] if i == 0 else ["--after-ns", str(after)]
        replay = cli("archive", "predict", *args, queue, "--as-of-ns", str(cut), *options)
        keys = [(p["stream"], p["n"]) for p in map(json.loads, replay.splitlines())]
        assert set(keys) == {k for k, (t, _) in visible.items() if after < t <= cut}
        assert len(keys) == len(set(keys)) and seen.isdisjoint(keys)
        pairs = [[*visible[k]] for k in keys] + [[None, None]]
        batch = dict(schema=inbox.SCHEMA, previous=head, run_id="run1", seq="S001",
                     predictor="model", streams=r["streams"], as_of_ns=cut, deliveries=pairs)
        path = work / f"{i}.json"
        path.write_text(json.dumps(batch), encoding="ascii")
        if i == 0:
            first = path
            # Discard stdout in the child. The caller has only its saved request.
            cli("inbox", "commit", box, path, discard=True)
        else:
            if i == 1:
                stop.set()
                try:
                    next(inbox.commit_stream(box, [batch], cancel=stop))
                except inbox.CancelledError:
                    stop.clear()
                else:
                    raise AssertionError("cancelled frame was accepted")
            else:
                bad = work / "future.json"
                bad.write_text(json.dumps(dict(batch, deliveries=[[cut+1, pairs[0][1]]])),
                               encoding="ascii")
                cli("inbox", "commit", box, bad, fail=True)
            assert inbox.reconcile(box, batch, anchor=head)["status"] == "absent"
            assert next(inbox.commit_stream(box, [batch], cancel=stop))["index"] == i+1
        verified = json.loads(cli("inbox", "reconcile", box, path, "--anchor", head))
        assert verified == inbox.reconcile(box, batch, anchor=head)
        assert verified["status"] == "committed"
        ack = verified["receipt"]
        head = ack["receipt"]
        assert json.loads(cli("inbox", "commit", box, path)) == ack
        rows = inbox.read(box, head)["rows"]
        assert [(p["stream"], p["n"]) for p in rows] == keys
        for p, key in zip(rows, keys, strict=True):
            assert p["predictor_visible_ns"] == visible[key][0] <= cut
        seen.update(keys)
        assert ack["cumulative"] == len(seen)
        after = cut
    db = box / inbox.FILE
    before = db.read_bytes()
    result = json.loads(cli("inbox", "reconcile", box, first, "--anchor", head))
    assert result["receipt"]["index"] == 1 and result["head"] == head
    other = work / "other.json"
    other.write_text(json.dumps(dict(json.loads(first.read_bytes()), deliveries=[])),
                     encoding="ascii")
    clash = json.loads(cli("inbox", "reconcile", box, other))
    assert clash["status"] == "conflict" and clash["receipt"] is None
    assert db.read_bytes() == before and source.read_bytes() == original and queue.read_bytes() == saved
    assert seen == set(visible) and inbox.status(box, expected_head=head)["batches"] == 3
    print(json.dumps(dict(host=sys.platform, build=hashlib.sha256(app.read_bytes()).hexdigest(),
                          head=head, unique=len(seen), unknown=len(entries)-len(seen), retries=3)))
