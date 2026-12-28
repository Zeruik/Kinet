"""Compare fixed offline layouts, independent of streaming flush jitter."""
import json
from pathlib import Path
from random import Random
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns
import tracemalloc
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from archive_trial import archive, core, decoder, store, synthetic


def check(ok):
    if not ok:
        raise RuntimeError("Layout verification failed")


def workload():
    cases, windows = [], []
    rng = Random(834)
    for i in range(4):
        rec = synthetic.generate(seed=101 + i, sequences=1)
        name = f"trial{i}"
        cases.append((name, rec))
        rows = sorted(core.events(rec), key=core._arrival)
        for j in range(5):
            start = (j * 1000 + rng.randrange(500)) * 10**6
            end = start + 10**9
            expected = [p for p in rows if start <= p["received_ns"] < end]
            check(expected)
            windows.append(((name, rows[0]["seq"], start, end), expected))
    return cases, [windows[i * 5 + j] for j in range(5) for i in range(4)]


def check_prefix(path):
    blocks = [json.loads(row)["record"] for row in (path / store.LOG).read_bytes().splitlines()]
    counts = [r["events"] for r in blocks if r["type"] == "block"]
    with (path / store.DATA).open("r+b") as f:
        f.truncate(f.seek(0, 2) - 1)
    info = archive.recover(path, path.with_name(path.name + "-prefix"))
    check(info["events"] == sum(counts[:-1]) and info["status"] == "recovered")
    return info["events"]


def run(tmp):
    cases, windows = workload()
    paths = {}
    for cap in (1024, 128):
        path = paths[cap] = tmp / str(cap)
        info = archive.create(path, cases, block_events=cap)
        check(info["events"] == sum(len(rec["events"]) for _, rec in cases))
        print(cap, info["events"], info["blocks"],
              sum(p.stat().st_size for p in path.iterdir()), flush=True)

    modes = [(cap, policy) for cap in paths for policy in ("direct", "cold", "repeat", "rotate")]
    caches = {m: decoder() for m in modes}
    original = archive._events

    def measure(mode, window):
        cap, policy = mode
        cached, cache = caches[mode]
        args, expected = window
        with patch.object(archive, "_events", original if policy == "direct" else cached):
            if policy in ("cold", "repeat"):
                cache.cache_clear()
            if policy == "repeat":
                check(list(archive.query(paths[cap], *args)) == expected)
            before = cache.cache_info()
            cpu = process_time_ns()
            start = perf_counter_ns()
            actual = list(archive.query(paths[cap], *args))
            elapsed = perf_counter_ns() - start
            cpu = process_time_ns() - cpu
            after = cache.cache_info()
            check(actual == expected)
            return (elapsed / 1e6, cpu / 1e6, after.hits - before.hits,
                    after.misses - before.misses)

    results = {m: [] for m in modes}
    for mode in modes:
        measure(mode, windows[-1])
        caches[mode][1].cache_clear()
    for j in range(2):
        for i, window in enumerate(windows):
            offset = i % len(modes)
            order = modes[offset:] + modes[:offset]
            for mode in (order if not j else reversed(order)):
                results[mode].append(measure(mode, window))

    for _, cache in caches.values():
        cache.cache_clear()
    for mode, rows in results.items():
        wall, cpu, hits, misses = zip(*rows)
        tracemalloc.start()
        for window in windows[:4]:
            measure(mode, window)
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        caches[mode][1].cache_clear()
        print(*mode, round(median(wall), 2), round(sorted(wall)[37], 2),
              [round(sorted(t)[18], 2) for t in (wall[:20], wall[20:])],
              round(median(cpu), 2), sum(hits), sum(misses), peak, flush=True)
        print(json.dumps(rows), flush=True)
    for cap, path in paths.items():
        print("verified prefix", cap, check_prefix(path), flush=True)


if __name__ == "__main__":
    with TemporaryDirectory(dir=ROOT) as scratch:
        run(Path(scratch))
