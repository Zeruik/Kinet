"""Synthetic segment boundary trial, CLI ingest and SDK reconstruction."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
import tracemalloc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examples.clock_window import MS, local, raw, sample
from kinet import clock_window, clocks, inbox


def digest(b):
    return sha256(b).hexdigest()


def cli(*args, data=None):
    p = subprocess.run([sys.executable, "-B", "-S", "-X", "utf8", "-m", "kinet", *args],
                       input=data, capture_output=True, cwd=ROOT, timeout=90)
    if p.returncode:
        raise ValueError(p.stderr.decode("utf8")[:300])
    return json.loads(p.stdout)


def segment(start, count, previous):
    rec, (doc, _) = sample()
    del doc["recording_sha256"]
    doc.update(schema="kinet.clock-roll/1", previous=previous, run_id="corridor", receipts=[])
    end = start + count
    for anchor in doc["anchors"]:
        domain = {"camera": "vision", "inertial": "imu", "queue": "processor"}[anchor["device"]]
        t = end - 2300 + (anchor["ordinal"] % 4) * 700
        anchor.update(source_ns=local(domain, t), reference_ns=t * MS, received_ns=(t + 1) * MS)
    deliveries = [[None, None]]
    if count:
        for s, period, delay in (("imu", 5, 4), ("vision", 40, 15)):
            for t in range(start, end, period):
                n = (t - 3000) // period
                values = dict(ax=n / 1000, ay=0.5) if s == "imu" else dict(cx=n / 100, cy=0.1)
                packet = dict(stream=s, n=n, seq="first", source_ns=local(s, t),
                              received_ns=(t + 1) * MS, flags=[], values=values)
                deliveries.append([(t + delay) * MS, packet])
                if n % 101:
                    doc["receipts"].append(dict(stream=s, n=n, epoch=0,
                        ready_ns=local("processor", t + 2), visible_ns=local("processor", t + 3),
                        known_ns=(t + delay) * MS))
        deliveries.append(deliveries[-1])
    batch = dict(schema=inbox.SCHEMA, previous=inbox.START, run_id="corridor", seq="first",
                 predictor="pose", streams=rec["streams"], as_of_ns=end * MS, deliveries=deliveries)
    return batch, doc


def export(root, window):
    for s, fields in (("imu", ["ax", "ay"]), ("vision", ["cx", "cy"])):
        with (root / (s + ".csv")).open("x", encoding="utf-8", newline="") as f:
            out = csv.writer(f)
            out.writerow(["subject", "session", "experiment", "timestamp_ns", "capture_lo_ns",
                          "visible_ns", "source_n", *[key + ("_m_s2" if s == "imu" else "_m")
                                                    for key in fields]])
            for row in window["rows"]:
                if row["stream"] == s:
                    low, high = row["capture_ns"]
                    out.writerow(["P1", "S1", "A", high, low, window["as_of_ns"], row["n"],
                                  *[row["values"][key] for key in fields]])


def trial(root):
    root.mkdir()
    inputs = []
    written, started = 0, perf_counter()
    previous = None
    for i in range(5):
        box, proof, state = (root / (s + str(i)) for s in ("box", "proof", "state"))
        cli("inbox", "init", box)
        batch, doc = segment(3000 + i * 5000, 5000 if i < 4 else 0, previous)
        if i == 4:
            batch["as_of_ns"] += 10 * MS
        ack = cli("inbox", "stream", box, data=raw(batch))
        written += ack["events"]
        doc["receipt"] = ack["receipt"]
        proof.write_bytes(raw(doc))
        opts = dict(receipt=ack["receipt"], evidence_sha256=digest(raw(doc)), seq="first",
                    predictor="pose", epoch=0, as_of_ns=ack["as_of_ns"])
        inputs.append((box, proof, opts))
        args = ["clock", "roll", box, "--checkpoint", state, "--evidence", proof]
        for key, value in opts.items():
            args.extend(["--" + key.replace("_", "-"), str(value)])
        if i:
            args.extend(["--previous", root / ("state" + str(i-1)), "--previous-sha256", previous])
        reply = cli(*args)
        previous = reply["checkpoint_sha256"]
        assert digest(state.read_bytes()) == previous
    elapsed = perf_counter() - started
    assert written == 4500
    if sys.platform.startswith("linux"):
        import resource
        print("CLI max child RSS KiB", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    final = json.loads(state.read_bytes())["window"]

    def scan():
        rows = []
        for i, (directory, source, options) in enumerate(inputs):
            data = source.read_bytes()
            assert digest(data) == options["evidence_sha256"]
            evidence = json.loads(data)
            del evidence["previous"]
            evidence["schema"] = "kinet.clock-prefix/1"
            b = raw(evidence)
            win = clock_window.prefix(directory, evidence=b, **dict(options, evidence_sha256=digest(b)))
            for r in win["rows"]:
                if final["as_of_ns"] - r["capture_ns"][0] <= clocks.TTL_NS[r["stream"]]:
                    rows.append(dict(r, segment=i+1))
        return rows, len(win["rows"])

    def resume():
        directory, source, options = inputs[-1]
        prior = (root / "state3").read_bytes()
        value, data = clock_window.roll(directory, evidence=source.read_bytes(), previous=prior,
                                       previous_sha256=doc["previous"], **options)
        assert digest(data) == previous
        return value["rows"], 0

    print("ingest+checkpoint CLI wall_ms", round(elapsed * 1000), "unique", written,
          "total_bytes", sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
          "max_checkpoint_bytes", max(p.stat().st_size for p in root.glob("state*")))
    # Independent capture grid, with the exact 35 ms age boundary withheld
    # because its non-zero uncertainty extends beyond the allowed age.
    expected = [("imu", n) for n in range(3996, 4000)] + [("vision", n) for n in range(496, 500)]
    assert [(r["stream"], r["n"]) for r in final["rows"]] == expected
    for fn in (scan, resume):
        samples = []
        for _ in range(3):
            begin = perf_counter()
            rows, fresh = fn()
            samples.append(round((perf_counter() - begin) * 1000, 2))
        duration = sorted(samples)[1]
        assert rows == final["rows"] and fresh == 0 and rows
        tracemalloc.start()
        try:
            assert fn()[0] == rows
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        print(fn.__name__, "median_ms", duration, "samples", samples, "peak_python_bytes", peak,
              "last_only", fresh, "retained", len(rows), "rows_sha256", digest(raw(rows)))
    export(root, final)


if __name__ == "__main__":
    trial(Path(sys.argv[1]).resolve())
