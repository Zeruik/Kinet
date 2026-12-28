"""Synthetic K08 probe. Run in its own process, never in the client."""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from random import Random
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kinet import archive, archive_store as store, cli, core, synthetic


def decoder():
    original = archive._events

    @lru_cache(maxsize=2)
    def decode(block, stored, header):
        return tuple(original(store.decode(block), stored, store.decode(header)))

    def cached(block, stored, header):
        for event in decode(store.encode(block), stored, store.encode(header)):
            yield deepcopy(event)

    return cached, decode


def trial(count, sources):
    cases = [(f"run{i}", sources[i % 2]) for i in range(count)]
    rng = Random(42)
    references = [core.events(rec) for rec in sources]
    queries = []
    for i in range(20):
        name, rec = cases[i % count]
        seq = rec["events"][0]["seq"]
        start = rng.randrange(6000) * 1_000_000
        end = start + 10**9
        expected = [p for p in references[i % 2]
                    if p["seq"] == seq and start <= p["received_ns"] < end]
        expected.sort(key=lambda p: (p["received_ns"], p["stream"], p["n"]))
        queries.append(((name, seq, start, end), expected))

    original = archive._events
    cached, decode = decoder()

    with TemporaryDirectory(dir=ROOT) as tmp:
        path = Path(tmp) / "archive"
        summary = archive.create(path, cases, codec="zlib", indexed=True)
        times = [[], []]
        for i, (args, expected) in enumerate([queries[0]] + queries):
            for mode in ((0, 1) if i % 2 else (1, 0)):
                with patch.object(archive, "_events", (original, cached)[mode]):
                    begin = perf_counter()
                    actual = list(archive.query(path, *args))
                    elapsed = (perf_counter() - begin) * 1000
                    if actual != expected:
                        raise ValueError("Window mismatch")
                    if i:
                        times[mode].append(elapsed)
                    if mode and actual:
                        actual[0]["flags"].append("mutated")
                        actual[0]["units"].clear()
        print(count, summary["events"], decode.cache_info(), flush=True)
        for name, values in zip(("original", "cache"), times):
            print(name, "median / p95 ms", round(median(values), 2),
                  round(sorted(values)[18], 2), flush=True)


if __name__ == "__main__":
    sources = [synthetic.generate(), cli.load(ROOT / "examples/figure-eight.csv")]
    for count in (2, 8, 32):
        trial(count, sources)
