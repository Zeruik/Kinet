"""Independent producer and CLI walkthrough. See docs/CLOCK-PREFIX.md."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from clock_window import MS, raw, sample

ROOT = Path(__file__).resolve().parents[1]
OLD = "8daf5487a89c82af96d6fdf466f51dd2da615f294202f918fe162238504eae18"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def trial(dest, reader):
    require(sha256(reader.read_bytes()).hexdigest() == OLD, "Use the original Kinet 0.6.0 PYZ")
    dest.mkdir()
    box = dest / "queue"
    python = [sys.executable, "-B", "-S", "-X", "utf8"]
    old = [*python, "-I", reader.resolve()]
    new = [*python, "-m", "kinet"]

    def run(program, *args, data=b"", failure=False):
        p = subprocess.run([*program, *args], cwd=ROOT, input=data, capture_output=True, timeout=30)
        require((p.returncode == 2 if failure else p.returncode == 0),
                p.stderr.decode("utf-8", "replace")[:300] or "Unexpected CLI status")
        return p.stdout

    rec, (proof, _) = sample()
    events = rec["events"]

    def request(previous, cut, pairs):
        return raw(dict(schema="kinet.inbox/1", previous=previous, run_id="hall",
                        seq="first", streams=rec["streams"], predictor="pose", as_of_ns=cut * MS,
                        deliveries=[[stamp * MS, events[i]] if i is not None else [None, None]
                                    for stamp, i in pairs]))

    start = json.loads(run(old, "inbox", "init", box))
    first = request(start["head"], 2490, [(2451, 1), (2488, 3), (2489, 5), (0, None)])
    # One complete request followed by a torn line. Recover with a fresh process.
    reply = run(old, "inbox", "stream", box, data=first + b'{"schema":', failure=True)
    ack = json.loads(reply)
    require(ack["events"] == 3, "first transaction missing")
    retry = json.loads(run(new, "inbox", "stream", box, data=first))
    require(retry == ack, "duplicate transaction counted")
    quiet = request(ack["receipt"], 2500, [(2489, 5), (0, None)])
    second = json.loads(run(new, "inbox", "stream", box, data=quiet))
    delta = json.loads(run(old, "inbox", "read", box, second["receipt"]))
    require(delta["rows"] == [] and second["cumulative"] == 3, "expected zero fresh rows")

    known = {1: 2452, 3: None, 5: 2489, 2: 2501, 6: 2505}

    def save(ack, indices):
        evidence = dict(proof, schema="kinet.clock-prefix/1", receipt=ack["receipt"],
                        run_id="hall", receipts=[
                            dict(proof["receipts"][i], known_ns=known[i] * MS if known[i] else None)
                            for i in indices])
        del evidence["recording_sha256"]
        file = dest / f"proof-{ack['index']}.json"
        file.write_bytes(raw(evidence))
        pin = sha256(raw(evidence)).hexdigest()
        args = ["clock", "prefix", box, "--receipt", ack["receipt"], "--evidence", file,
                "--evidence-sha256", pin, "--seq", "first", "--predictor", "pose",
                "--epoch", "0", "--as-of-ns", str(ack["as_of_ns"])]
        print("batch", ack["index"], "receipt", ack["receipt"], "evidence", pin)
        return args

    early = save(second, [1, 3, 5])
    before = run(new, *early)
    require([(r["stream"], r["n"]) for r in json.loads(before)["rows"]] ==
            [("imu", 1), ("vision", 1)], "lost retained events or included unknown")
    third = request(second["receipt"], 2505, [(2500, 2), (2504, 6)])
    require(not run(old, "inbox", "stream", box, data=third, failure=True),
            "backdated event was accepted")
    # A different simulated delivery, 1 ns after the already sealed boundary.
    # Its upstream upper bound still straddles this downstream observation.
    alternative = json.loads(third)
    alternative["deliveries"][0][0] += 1
    end = json.loads(run(old, "inbox", "stream", box, data=raw(alternative)))
    late = save(end, [1, 2, 3, 5, 6])
    after = json.loads(run(new, *late))
    require([(r["stream"], r["n"]) for r in after["rows"]] ==
            [("imu", 1), ("imu", 2), ("vision", 1)], "incorrect order or timing")
    require(before == run(new, *early), "later batch changed earlier output")
    require(not run(new, *early[:-1], "2505000000", failure=True), "cutoff mismatch produced rows")
    require(json.loads(run(old, "inbox", "status", box))["events"] == 5, "old reader mismatch")
    print("prefix trial passed, delta=0 retained=2 later=3 unique=5 early_sha256=" + sha256(before).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("reader", type=Path)
    args = parser.parse_args()
    trial(args.dest.resolve(), args.reader)
