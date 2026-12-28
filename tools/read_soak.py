"""Independent readback of local receipt_soak output, without importing Kinet."""
from pathlib import Path
import hashlib
import json
import sys
import zlib


def require(ok):
    if not ok:
        raise ValueError("Inconsistent soak evidence")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def audit(folder, stats):
    raw = json.loads((folder / "raw.json").read_bytes())
    acks = raw["acks"]
    recovered = folder / "prefix"
    previous = "0" * 64
    confirmed = events = blocks = matched = 0
    seal = None
    with (recovered / "blocks.bin").open("rb") as data, \
            (recovered / "receipts.jsonl").open("rb") as records, \
            (folder / "source" / "receipts.jsonl").open("rb") as source:
        for line in records:
            require(seal is None)
            obj = json.loads(line)
            digest = obj.pop("digest")
            require(previous == obj["prev"])
            require(sha(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()) == digest)
            previous = digest
            rec = obj["record"]
            if rec["type"] == "seal":
                seal = rec
                continue
            require(source.readline() == line)
            if rec["type"] == "begin":
                run = rec["run_id"]
                run_events = 0
            if rec["type"] != "block":
                continue
            require(rec["offset"] == data.tell() and 0 < rec["stored"] <= 262144)
            payload = data.read(rec["stored"])
            require(sha(payload) == rec["sha256"])
            require(rec["codec"] in ("raw", "zlib") and 0 < rec["raw"] <= 262144)
            if rec["codec"] == "zlib":
                decoder = zlib.decompressobj()
                payload = decoder.decompress(payload, rec["raw"] + 1)
                require(decoder.eof and not decoder.unused_data)
            rows = payload.splitlines()
            require(len(rows) == rec["events"] and len(payload) == rec["raw"])
            for row in rows:
                require(row.partition(b"\t")[0] == str(run_events).encode())
                run_events += 1
            events += len(rows)
            blocks += 1
            if matched < len(acks) and acks[matched]["receipt"] == digest:
                matched += 1
                require(acks[matched-1] == dict(schema="kinet.receipt/1", id=matched, run_id=run,
                                                receipt=digest, events=events, blocks=blocks,
                                                run_events=run_events))
                confirmed = events
        require(not data.read(1) and not source.read(1))
    require(seal and seal["recovery"]["unknown_tail"] and seal["events"] == events)
    require(matched == len(acks) == stats["verified_receipts"])
    require(confirmed == stats["confirmed"] <= events == stats["recovered"])
    require(stats["sent"] - events == stats["missing"])
    require(stats["sent"] == 2048 * stats["epochs"] + 13)
    require(matched == (2048 * stats["epochs"] // stats["batch"] if stats["batch"] else 0))
    require(len(raw["samples"].get("marker", [])) == matched)
    require(len(raw["samples"].get("oldest", [])) == matched)
    require(stats["sync_calls"] == 2 * blocks + 2 * stats["epochs"])
    require(len(raw["samples"]["burst"]) == stats["epochs"] * 32)
    for key, values in raw["samples"].items():
        ordered = sorted(values)
        require(stats[key + "_ms"] == [round(ordered[(len(values)*q-1)//100]/1e6, 4)
                                       for q in (50, 95, 99)])


def main():
    inputs = set()
    for name in sys.argv[1:]:
        root = Path(name).resolve()
        require(root.is_relative_to(Path(__file__).resolve().parents[1]))
        results = json.loads((root / "results.json").read_bytes())
        require([r["batch"] for r in results] == [0, 64, 256, 256, 64, 0])
        for i, stats in enumerate(results):
            audit(root / str(i), stats)
            inputs.add(stats["input_sha256"])
        print(results[0]["host"], sum(r["verified_receipts"] for r in results), "receipts checked")
    require(len(inputs) == 1)


if __name__ == "__main__":
    main()
