"""Bounded synthetic Kinet receipt experiment. No device access."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from stop_trial import check, peak
from kinet import archive, archive_store as store, core, synthetic

now = time.perf_counter_ns
BURST = 64
SIZE = 2048
TAIL = 13


def fixture(epoch):
    record = synthetic.generate(seed=9200 + epoch, sequences=1, seconds=16)
    for p in record["events"]:
        if p["stream"] == "imu" and p["n"] % 101 == 9:
            p["received_ns"] += 95_000_000
    record["events"].sort(key=core._arrival)
    core.validate(record)
    return record


def worker(out, batch, epochs):
    stats = defaultdict(int)
    samples = defaultdict(list)
    acks = []
    digest = hashlib.sha256()
    encode = store.encode
    for name in ("sync", "write", "encode", "decode"):
        def timed(*args, fn=getattr(store, name), key=name, **kwargs):
            start = now()
            result = fn(*args, **kwargs)
            stats[key + "_ns"] += now() - start
            stats[key + "_calls"] += 1
            if key == "write":
                stats["logical_bytes"] += len(args[1])
            if key == "sync":
                samples["sync"].append(now() - start)
            return result
        setattr(store, name, timed)

    def ack(value):
        acks.append(value)

    def stream():
        pending = []
        ident = 0
        sent = 0
        for epoch in range(epochs):
            r = fixture(epoch)
            name = f"epoch{epoch}"
            yield next(archive.ndjson(name, r))
            for i, p in enumerate(r["events"][:SIZE + (TAIL if epoch == epochs-1 else 0)], 1):
                if i % BURST == 1:
                    time.sleep(0.025)
                    burst = now()
                t = now()
                snapshot = {**p, "values": p["values"].copy(), "flags": p["flags"].copy()}
                u = now()
                wire = encode(snapshot) + b"\n"
                stats["producer_encode_ns"] += now() - u
                stats["copy_ns"] += u - t
                digest.update(wire)
                if batch:
                    pending.append(t)
                yield wire
                sent += 1
                if i == 17:
                    yield wire
                if batch and i % batch == 0:
                    ident += 1
                    marker = encode(dict(kind="checkpoint", id=ident, schema="kinet.checkpoint/1")) + b"\n"
                    start = now()
                    yield marker
                    end = now()
                    samples["marker"].append(end - start)
                    samples["oldest"].append(end - pending[0])
                    pending.clear()
                    last = acks[-1]
                    check((last["id"], last["run_id"], last["events"], last["run_events"]) ==
                          (ident, name, sent, i), "incorrect prefix")
                    if i == batch:
                        yield marker
                        check(acks.pop() == last, "retry changed receipt")
                if i % BURST == 0:
                    samples["burst"].append(now() - burst)
            if epoch < epochs - 1:
                yield b'{"kind":"end"}' + b"\n"
        stats.update(elapsed_ns=now()-started, cpu_ns=time.process_time_ns()-cpu,
                     peak_bytes=peak(os.getpid()), sent=sent, input_sha256=digest.hexdigest())
        (out / "raw.json").write_text(json.dumps(dict(stats=stats, samples=samples, acks=acks)), "utf8")
        (out / "ready").touch(exist_ok=False)
        time.sleep(60)
        raise TimeoutError("parent did not stop writer")

    lines = stream()

    class Input:
        def readline(self, limit):
            data = next(lines)
            check(len(data) <= limit, "row too large")
            return data

    cpu = time.process_time_ns()
    started = now()
    archive.ingest(out / "source", Input(), on_checkpoint=ack if batch else None)


def verify(out, batch, epochs):
    raw = json.loads((out / "raw.json").read_text("utf8"))
    stats = raw["stats"]
    acks = raw["acks"]
    check(len(acks) == (epochs * SIZE // batch if batch else 0), "receipt count")
    dst = out / "prefix"
    t = now()
    info = archive.recover(out / "source", dst)
    stats["recover_ns"] = now() - t
    check(info["recovery"]["unknown_tail"] and info["sealed_runs"] == epochs-1, "tail not marked")
    scan = store.Audit(dst, deep=True)
    matched = 0
    count = 0
    epoch = -1
    for rec, _, rows, _ in scan.scan():
        if rec["type"] == "begin":
            epoch += 1
            r = fixture(epoch)
            check(rec["run_id"] == f"epoch{epoch}" and rec["streams"] == r["streams"]
                  and rec["source"] == r["source"], "metadata mismatch")
            ordinal = 0
        if rec["type"] == "block":
            for index, p, payload in rows:
                check(index == ordinal and payload == store.encode(r["events"][ordinal]), "packet mismatch")
                ordinal += 1
                count += 1
            if matched < len(acks) and scan.head == acks[matched]["receipt"]:
                a = acks[matched]
                check((a["events"], a["blocks"], a["run_events"], a["run_id"]) ==
                      (count, scan.blocks, ordinal, rec["run_id"]), "wrong receipt")
                matched += 1
        if rec["type"] == "end":
            check(ordinal == SIZE and rec["retries"] == 1, "bad retry accounting")
    check(epoch == epochs-1 and matched == len(acks) and count == info["events"], "incomplete audit")
    confirmed = acks[-1]["events"] if acks else 0
    check(confirmed <= count <= stats["sent"], "confirmed loss")
    stats.update(epochs=epochs, batch=batch, verified_receipts=matched, confirmed=confirmed, recovered=count,
                 unconfirmed=stats["sent"]-confirmed, missing=stats["sent"]-count,
                 eps=round(stats["sent"]*1e9/stats["elapsed_ns"], 2),
                 host=sys.platform, python=platform.python_version())
    for key, values in raw["samples"].items():
        values.sort()
        stats[key + "_ms"] = [round(values[math.ceil(len(values)*q/100)-1]/1e6, 4) for q in (50, 95, 99)]
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, default=32, choices=range(2, 33))
    parser.add_argument("--worker", type=int, choices=(0, 64, 256))
    args = parser.parse_args()
    root = args.output.resolve()
    check(root.is_relative_to(ROOT), "use an unused project subdirectory")
    if args.worker is not None:
        check(root.is_dir() and not any(root.iterdir()), "worker needs an empty folder")
        worker(root, args.worker, args.epochs)
        return
    root.mkdir()
    results = []
    for n, batch in enumerate((0, 64, 256, 256, 64, 0)):
        out = root / str(n)
        out.mkdir()
        cmd = [sys.executable, "-I", "-S", "-B", __file__, str(out),
               "--worker", str(batch), "--epochs", str(args.epochs)]
        with subprocess.Popen(cmd) as proc:
            try:
                deadline = time.monotonic() + 180
                while not (out / "ready").exists():
                    check(proc.poll() is None and time.monotonic() < deadline, "worker failed or stalled")
                    time.sleep(0.1)
                check(proc.poll() is None, "worker failed")
                proc.kill()
                check(proc.wait(timeout=10) != 0, "expected forced stop")
            finally:
                if proc.poll() is None:
                    proc.kill()
        result = verify(out, batch, args.epochs)
        results.append(result)
        check(result["input_sha256"] == results[0]["input_sha256"], "input changed")
        (root / "results.json").write_text(json.dumps(results, indent=2) + "\n", "utf8")
        print(n, batch, result["eps"], result["missing"], result.get("marker_ms"), flush=True)


if __name__ == "__main__":
    main()
