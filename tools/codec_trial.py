"""Interleave the old codec construction and per-thread reuse on identical queries."""
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import tracemalloc
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from layout_trial import archive, check, core, store, workload, check_prefix


def old_encode(obj):
    try:
        return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("ascii")
    except (TypeError, RecursionError, UnicodeError, ValueError):
        raise ValueError("Unsupported JSON in archive") from None


def old_decode(raw):
    store.require(0 < len(raw) <= store.ROW_BYTES, "Archive row exceeds 8 KiB or is empty")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=core._unique,
                         parse_constant=core._number, parse_float=core._number,
                         parse_int=core._number)
    except (RecursionError, ValueError):
        raise ValueError("Malformed archive JSON row") from None
    store.require(type(obj) is dict, "Archive rows must be objects")
    return obj


def compare(path):
    cases, windows = workload()
    archive.create(path, cases, block_events=128)
    results = {}
    for label in ("fresh", "reuse"):
        results[label] = {"ms": [], "peak": []}
    codecs = {"fresh": (old_encode, old_decode), "reuse": (store.encode, store.decode)}

    def query(label, args, expected, memory=False):
        encode, decode = codecs[label]
        with patch.multiple(store, encode=encode, decode=decode):
            if memory:
                tracemalloc.start()
            start = perf_counter_ns()
            events = list(archive.query(path, *args))
            elapsed = (perf_counter_ns() - start) / 1e6
            if memory:
                results[label]["peak"].append(tracemalloc.get_traced_memory()[1])
                tracemalloc.stop()
            check(events == expected)
            return elapsed

    for label in codecs:
        query(label, *windows[0])
    for i in range(2):
        for j, window in enumerate(windows):
            for label in (codecs if (i + j) % 2 else reversed(codecs)):
                results[label]["ms"].append(query(label, *window))
    for window in windows[:4]:
        for label in codecs:
            query(label, *window, memory=True)
    check(check_prefix(path) == 3174)
    return results


if __name__ == "__main__":
    with TemporaryDirectory(dir=ROOT) as tmp:
        results = compare(Path(tmp) / "archive")
    for label, data in results.items():
        t = data["ms"]
        print(label, median(t), sorted(t)[37], sorted(t[:20])[18], sorted(t[20:])[18],
              max(data["peak"]), file=sys.stderr)
    print(json.dumps(results, separators=(",", ":")))
