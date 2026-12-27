"""Bounded, offline measurements of Kinet's real processing and replay paths."""

from __future__ import annotations

from hashlib import sha256
from math import ceil
from statistics import median
import sys
from time import get_clock_info, perf_counter_ns
import tracemalloc

from . import __version__, core, dataset, learning, runtime, synthetic

_SOURCE = {"seed": 42, "sequences": 4, "seconds": 3}
_HZ = 20
_REPEATS = 5


def _stats(ns: list[int]) -> dict:
    """Nearest-rank latency percentiles in microseconds."""
    ordered = sorted(ns)
    return {
        "count": len(ns),
        "p50_us": ordered[ceil(0.50 * len(ns)) - 1] / 1_000,
        "p95_us": ordered[ceil(0.95 * len(ns)) - 1] / 1_000,
        "max_us": ordered[-1] / 1_000,
    }


def _throughput(operation, count: int) -> dict:
    """Time complete calls, excluding one warm-up and all result validation."""
    if operation() != count:
        raise ValueError("unexpected benchmark output count")
    durations = []
    for _ in range(_REPEATS):
        start = perf_counter_ns()
        actual = operation()
        durations.append(perf_counter_ns() - start)
        if actual != count:
            raise ValueError("inconsistent benchmark output count")
    elapsed = median(durations)
    return {
        "median_ms": elapsed / 1_000_000,
        "items_per_s": round(count * 1_000_000_000 / max(1, elapsed), 2),
        "runs_ms": [duration / 1_000_000 for duration in durations],
    }


def _paced(events: list[dict]) -> dict:
    first = events[0]
    sample = [event for event in events if event["seq"] == first["seq"]
              and event["t_ns"] - first["t_ns"] <= 1_000_000_000]
    offsets = []
    anchor = perf_counter_ns()
    for event in core.replay(sample, speed=1.0):
        elapsed = perf_counter_ns() - anchor
        offsets.append(elapsed - (event["t_ns"] - first["t_ns"]))
    if len(offsets) != len(sample) or len(offsets) < 2:
        raise ValueError("paced replay did not deliver the benchmark sample")
    return {
        "rate": 1,
        "span_ms": (sample[-1]["t_ns"] - first["t_ns"]) / 1_000_000,
        "elapsed_ms": elapsed / 1_000_000,
        "early_count": sum(delta < 0 for delta in offsets),
        "abs_schedule_error": _stats([abs(delta) for delta in offsets]),
    }


def _memory(operation) -> dict:
    # Never reset or stop another profiler's tracing session.
    if tracemalloc.is_tracing():
        return {"peak_bytes": None, "reason": "tracemalloc was already active"}
    tracemalloc.start(1)
    try:
        operation()
        return {"peak_bytes": tracemalloc.get_traced_memory()[1]}
    finally:
        tracemalloc.stop()


def measure() -> dict:
    """Return JSON-safe, synthetic-only measurements without machine identifiers."""
    recording = synthetic.generate(**_SOURCE)
    text = core.dumps(recording)
    source_id = sha256(text.encode("utf-8")).hexdigest()
    events = core.events(recording)
    frames = core.align(recording, hz=_HZ)

    def parse_align() -> int:
        return len(core.align(core.loads(text), hz=_HZ))

    def replay() -> int:
        return sum(1 for _ in core.replay(events, speed=0))

    data = dataset.build(frames, source_id, hz=_HZ)
    predictor = runtime.SoftwareAdapter(runtime.convert(learning.fit(data)))
    window, _ = next(dataset.windows(data, "test"))
    reference = predictor.predict(window)
    times = []
    for _ in range(200):
        start = perf_counter_ns()
        prediction = predictor.predict(window)
        times.append(perf_counter_ns() - start)
        if prediction != reference:
            raise ValueError("inconsistent inference on repeated inputs")

    return {
        "schema": "kinet.benchmark/1",
        "kinet": __version__,
        "clock_resolution_ns": round(get_clock_info("perf_counter").resolution * 1e9, 3),
        "platform": sys.platform,
        "python": ".".join(map(str, sys.version_info[:3])),
        "source": {**_SOURCE, "hz": _HZ, "source_id": source_id,
                   "events": len(events), "frames": len(frames), "bytes": len(text.encode("utf-8"))},
        "parse_align_frames": _throughput(parse_align, len(frames)),
        "immediate_events": _throughput(replay, len(events)),
        "paced_replay": _paced(events),
        "software_predict": _stats(times),
        "parse_align_tracemalloc": _memory(parse_align),
        "method": "See docs/BUILD.md. Synthetic CPU measurements only.",
    }
