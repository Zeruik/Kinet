"""Single process query attribution. No changes to archive files after creation."""
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns as now
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import archive_trial
from layout_trial import archive, check, core, decoder, store, workload


def profile(tmp):
    cases, windows = workload()
    archive.create(tmp, cases, block_events=128)
    modes = ("direct", "cold", "repeat", "rotate")
    decoders = {m: decoder() for m in modes}
    original = archive._events
    rows = {m: [] for m in modes}
    totals = Counter()
    depth = 0

    def timed(fn, name):
        def call(*args, **kwargs):
            nonlocal depth
            if depth:
                return fn(*args, **kwargs)
            depth += 1
            start = now()
            try:
                return fn(*args, **kwargs)
            finally:
                totals[name] += now() - start
                depth -= 1
        return call

    original_candidates = store.candidates

    def candidates(*args):
        step = timed(original_candidates(*args).__next__, "index")
        while True:
            try:
                yield step()
            except StopIteration:
                return

    with ExitStack() as stack:
        stack.enter_context(patch.object(store, "candidates", candidates))
        for mod, key, name in [
            (store, "file_digest", "index_hash"), (store, "unpack", "read_hash"),
            (store, "raw_bytes", "inflate"), (store, "decode", "parse"),
            (store, "encode", "canonical"), (core, "validate", "schema"),
            (store, "summarize", "summary"), (archive_trial, "deepcopy", "copy")
        ]:
            stack.enter_context(patch.object(mod, key, timed(getattr(mod, key), name)))
        for i, (args, expected) in enumerate(windows):
            off = i % len(modes)
            for mode in modes[off:] + modes[:off]:
                cached, cache = decoders[mode]
                with patch.object(archive, "_events", original if mode == "direct" else cached):
                    if mode in ("repeat", "cold"):
                        cache.cache_clear()
                    if mode == "repeat":
                        check(list(archive.query(tmp, *args)) == expected)
                    totals.clear()
                    start = now()
                    actual = list(archive.query(tmp, *args))
                    elapsed = now() - start
                    check(actual == expected)
                    totals["other"] = elapsed - sum(totals.values())
                    totals["wall"] = elapsed
                    rows[mode].append({k: round(v / 1e6, 5) for k, v in totals.items()})
    return rows


if __name__ == "__main__":
    with TemporaryDirectory(dir=ROOT) as scratch:
        results = profile(Path(scratch) / "archive")
    for mode, rows in results.items():
        for name in sorted(set().union(*rows)):
            data = sorted(r.get(name, 0) for r in rows)
            print(mode, name, round(median(data), 3), round(data[18], 3), file=sys.stderr)
    print(json.dumps(results, separators=(",", ":")))
