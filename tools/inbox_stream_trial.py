"""Offline stdin, writer contention and SDK parity on a trusted local build."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]


def check(ok, message="stream trial mismatch"):
    if not ok:
        raise RuntimeError(message)


def wire(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"))+"\n").encode()


def trial(app, measure):
    app = app.resolve(strict=True)
    check(app.is_relative_to(ROOT) and app.suffix == ".pyz")
    sys.path.insert(0, str(app))
    from kinet import inbox, synthetic
    r = synthetic.generate(seed=115, seconds=3, sequences=1)
    cuts = [i * 200_000_000 for i in range(1, 17)]
    times = [(p["received_ns"] + (75_000_000 if p["n"] % 7 == 3 else 0), p)
             for p in r["events"] if p["stream"] != "telemetry"]
    prev = -1
    groups = []
    for t in cuts:
        groups.append([[v, p] for v, p in times if prev < v <= t] + [[None, None]])
        prev = t
    batches = []
    receipts = []
    command = [sys.executable, "-I", "-S", "-B", str(app), "inbox"]
    with tempfile.TemporaryDirectory(dir=ROOT/".work", prefix="stream ") as work:
        folder = Path(work)/"CLI"
        inbox.create(folder)
        cmd = [*command, "stream", str(folder)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as child:
            timer = threading.Timer(90, child.kill)
            timer.start()
            try:
                head = inbox.START
                for i, cut in enumerate(cuts):
                    batch = dict(schema=inbox.SCHEMA, previous=head, run_id="session", seq="S001",
                                 predictor="model", streams=r["streams"], as_of_ns=cut, deliveries=groups[i])
                    batches.append(batch)
                    child.stdin.write(wire(batch))
                    child.stdin.flush()
                    receipt = json.loads(child.stdout.readline())
                    check(receipt["previous"] == head and receipt["index"] == i+1)
                    head = receipt["receipt"]
                    receipts.append(receipt)
                    if i == 0:
                        check(inbox.status(folder, expected_head=head)["batches"] == 1)
                        check(inbox.commit(folder, batch) == receipt)
                # A valid JSON object without a terminating LF is not a frame.
                pending = dict(batch, previous=head, deliveries=[], as_of_ns=cut+1)
                out, err = child.communicate(wire(pending)[:-1], timeout=20)
                check(child.returncode == 2 and not out and b"LF-terminated" in err)
            finally:
                timer.cancel()
                if child.poll() is None:
                    child.kill()
        check(inbox.status(folder, expected_head=head)["events"] == len(times))
        stale = dict(pending, previous=inbox.START)
        def rejected(data, reason):
            result = subprocess.run(cmd, input=data, capture_output=True, timeout=30)
            check(result.returncode == 2 and not result.stdout and reason in result.stderr,
                  "expected rejection " + reason.decode())
        rejected(wire(stale)+wire(pending), b"Stale")
        db = sqlite3.connect(folder/inbox.FILE)
        try:
            db.execute("BEGIN IMMEDIATE")
            rejected(wire(pending), b"inbox[busy]")
        finally:
            db.close()
        check(inbox.status(folder, expected_head=head)["batches"] == len(cuts))
        replay = subprocess.run(cmd, input=wire(batches[0])+wire(batches[-1]),
                                capture_output=True, timeout=30, check=True)
        check(list(map(json.loads, replay.stdout.splitlines())) == [receipts[0], receipts[-1]])
        for i in (0, 7, 15):
            ack = receipts[i]
            reply = json.loads(subprocess.check_output([*command, "read", folder, ack["receipt"]], timeout=30))
            check(reply["receipt"] == ack)
            ref = sorted((v, p["received_ns"], p["stream"], p["n"]) for v, p in groups[i] if v is not None)
            check([(p["predictor_visible_ns"], p["received_ns"], p["stream"], p["n"])
                   for p in reply["rows"]] == ref)
        results = []
        for run, mode in enumerate(("single", "stream", "stream", "single") if measure else ("stream",)):
            d = Path(work)/str(run)
            inbox.create(d)
            source = iter(inbox.commit_stream(d, batches)) if mode == "stream" else None
            elapsed = []
            for batch, ack in zip(batches, receipts, strict=True):
                start = time.perf_counter_ns()
                result = next(source) if source is not None else inbox.commit(d, batch)
                elapsed.append(time.perf_counter_ns()-start)
                check(result == ack)
            if source is not None:
                source.close()
            check(inbox.status(d, expected_head=head)["events"] == len(times))
            results.append(dict(mode=mode, ns=elapsed, total_ms=round(sum(elapsed)/1e6, 3)))
        print(json.dumps(dict(host=sys.platform, pyz=hashlib.sha256(app.read_bytes()).hexdigest(),
                              head=head, events=len(times), batches=len(cuts), busy=True,
                              partial_rejected=True, stale_rejected=True, runs=results)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--measure", action="store_true")
    args = parser.parse_args()
    trial(args.app, args.measure)
