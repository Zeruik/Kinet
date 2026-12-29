"""Compare full and suffix reads of the same pinned synthetic archive."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import tracemalloc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.roll_trial import segment, raw, local, MS, digest
from kinet import archive_store, clock_window

PY = [sys.executable, "-I", "-S", "-B"]
OLD = "8daf5487a89c82af96d6fdf466f51dd2da615f294202f918fe162238504eae18"


def ms():
    return time.perf_counter_ns() / 1e6


def slots(folder, *, keep):
    """Example only. Recycle exclusively files created by this invocation."""
    if keep != 2:
        raise ValueError("Select two-slot rotation explicitly")
    folder.mkdir()
    owned = {}

    def save(i, state):
        slot = folder / f"index-{i % keep}"
        pending = folder / f"new-{i}"
        with pending.open("xb") as f:
            f.write(state)
            f.flush()
            os.fsync(f.fileno())
        if slot in owned:
            archive_store.regular(slot)
            if digest(slot.read_bytes()) != owned[slot]:
                raise ValueError("Refuse to rotate a changed checkpoint")
            pending.replace(slot)
        else:
            os.link(pending, slot)
            pending.unlink()
        owned[slot] = digest(state)
        return slot
    return save


def run(root, reader, sizes):
    root.mkdir()
    archive = root / "archive"
    archive.mkdir()
    save = slots(root / "cache", keep=2)
    catalog = dict(schema="kinet.clock-catalog/1", seq="first", predictor="pose", epoch=0, segments=[])
    cut = 3000
    total = 0
    state = pin = last = None
    index_ms = ingest_ms = 0
    observations = sha256()
    results = []
    expected_count = sum(sizes) * 225 // 1000
    original = {}
    begin = ms()
    for i, size in enumerate([*sizes, 0]):
        box = archive / f"box-{i:04d}"
        proof = archive / f"proof-{i:04d}.json"
        batch, doc = segment(cut, size, pin)
        cut += size or 10
        batch["as_of_ns"] = cut * MS
        # Shared 500 ms sync schedule. Only anchors received by this decision.
        for anchor in doc["anchors"]:
            t = ((cut - 2) // 500 - 3 + anchor["ordinal"] % 4) * 500
            name = {"camera": "vision", "queue": "processor", "inertial": "imu"}[anchor["device"]]
            anchor.update(id=f"{name}-{t}", source_ns=local(name, t),
                          reference_ns=t * MS, received_ns=(t + 2) * MS)
        if size:
            ordered = sorted(batch["deliveries"][1:-1],
                             key=lambda item: (item[0], item[1]["stream"], item[1]["n"]))
            batch["deliveries"] = [[None, None], *ordered, ordered[-1]]
            for delivery in ordered:
                observations.update(raw(delivery))
        start = ms()
        call = [*PY, reader, "inbox"]
        subprocess.check_output([*call, "init", box], timeout=30)
        ack = json.loads(subprocess.check_output([*call, "stream", box], input=raw(batch), timeout=60))
        total += ack["events"]
        doc["receipt"] = ack["receipt"]
        with proof.open("xb") as f:
            f.write(raw(doc))
        ingest_ms += ms() - start
        start = ms()
        data = proof.read_bytes()
        view, state = clock_window.roll(box, ack["receipt"], data, evidence_sha256=digest(data),
            seq="first", predictor="pose", epoch=0, as_of_ns=cut * MS,
            previous=last.read_bytes() if last else None, previous_sha256=pin)
        previous = last
        last = save(i, state)
        pin = digest(state)
        catalog["segments"].append(dict(receipt=ack["receipt"], as_of_ns=cut * MS,
                                        proof_sha256=digest(data), checkpoint_sha256=pin))
        index_ms += ms() - start
        if i < len(sizes) - 1:
            continue
        label = "busy" if size else "idle"
        manifest = root / (label + ".json")
        manifest.write_bytes(raw(catalog))
        catalog_pin = digest(raw(catalog))
        assert total == expected_count
        for f in archive.rglob("*"):
            if f.is_file() and f not in original:
                original[f] = digest(f.read_bytes())
        normalized = sorted(({k: v for k, v in row.items() if k != "segment"}
                             for row in view["rows"]), key=lambda r: (r["stream"], r["n"]))
        keys = [(r["stream"], r["n"]) for r in normalized]
        imu, vision = sum(sizes) // 5, sum(sizes) // 40
        assert keys == ([("imu", n) for n in range(imu - (6 if size else 4), imu)] +
                        [("vision", n) for n in range(vision - 4, vision)]), keys
        results.append(digest(raw(normalized)))
        print(label, "tail_events", ack["events"], "rows", len(keys), "window", results[-1],
              "ingest_ms", round(ingest_ms, 2), "index_ms", round(index_ms, 2),
              "catalog", catalog_pin, flush=True)
        for suffix in (False, True):
            def read():
                return clock_window.recover(archive, manifest.read_bytes(),
                    catalog_sha256=catalog_pin, as_of_ns=cut * MS,
                    resume=previous.read_bytes() if suffix else None)
            timings = []
            for _ in range(3):
                start = ms()
                output, rebuilt = read()
                timings.append(round(ms() - start, 2))
                assert rebuilt == state and output == view
            tracemalloc.start()
            try:
                assert read()[1] == state
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
            print(label, "resume" if suffix else "full", "median_ms", sorted(timings)[1],
                  "samples", timings, "peak_python_bytes", peak, flush=True)
        if size:
            # Before another rotation, test a fresh process from the exact predecessor.
            cmd = [sys.executable, "-B", "-S", "-m", "kinet", "clock", "recover", archive,
                   "--catalog", manifest, "--catalog-sha256", catalog_pin, "--as-of-ns", str(cut * MS)]
            target = root / "recovered.json"
            start = ms()
            answer = json.loads(subprocess.check_output([*cmd, "--resume", previous, "--checkpoint", target],
                                                        cwd=ROOT, timeout=60))
            assert answer["checkpoint_sha256"] == pin and target.read_bytes() == state
            print("busy CLI read+write_ms", round(ms() - start, 2))
    assert original == {p: digest(p.read_bytes()) for p in archive.rglob("*") if p.is_file()}
    print("archive unchanged", len(original), "files, unique", total)
    files = [p for p in root.rglob("*") if p.is_file()]
    def size_of(group):
        return sum(p.stat().st_size for p in group)
    print("disk_bytes", size_of(files), "archive", size_of(p for p in files if archive in p.parents),
          "cache", size_of((root / "cache").iterdir()), "incl_trials_ms", round(ms() - begin))
    if sys.platform.startswith("linux"):
        import resource
        print("RSS_KiB process", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
              "max_child", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    return observations.hexdigest(), results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("reader", type=Path)
    parser.add_argument("--seconds", type=int, choices=(20, 60), default=20)
    args = parser.parse_args()
    dest, reader = args.dest.resolve(), args.reader.resolve()
    count = args.seconds // 5
    if digest(reader.read_bytes()) != OLD:
        raise ValueError("Expected public Kinet 0.6.0 PYZ")
    dest.mkdir()
    a = run(dest / "even", reader, [5000] * count)
    b = run(dest / "split", reader, [5000] * (count - 1) + [4960, 40])
    assert a == b, (a, b)
    print("identical observations and normalized windows", a)
