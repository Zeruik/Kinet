"""Compare installed SDK and manual causal selection on a trusted Kinet zipapp."""
import hashlib
import json
from pathlib import Path
import statistics
import sys
import tempfile
import threading
import time
import tracemalloc

root = Path(__file__).resolve().parents[1]
app = Path(sys.argv[1]).resolve()
if not app.is_relative_to(root) or app.suffix != ".pyz" or not __debug__:
    raise SystemExit("Use a trusted project-local pyz and enable assertions")
sys.path.insert(0, str(app))
from kinet import archive, synthetic, core

r = synthetic.generate(seed=71, sequences=1, seconds=4)
r["events"] = [p for p in r["events"] if p["stream"] != "vision" or p["received_ns"] < core.NS]
expected = sorted(core.events(r), key=core._arrival)
results = dict(host=sys.platform, sha256=hashlib.sha256(app.read_bytes()).hexdigest(), events=len(expected))
with tempfile.TemporaryDirectory(dir=root / ".work") as tmp:
    path = Path(tmp) / "data"
    with archive.Writer(path) as writer:
        writer.begin("trial", r["source"], r["streams"])
        for packet in sorted(r["events"], key=core._arrival):
            assert writer.append(packet)
        assert writer.flush()["events"] == len(expected)
        writer.end()
    args = path, "trial", "S001"
    assert archive.read(*args[:2])["events"] == sorted(r["events"], key=core._arrival)
    try:
        list(core.replay(archive.query(*args, 0, 4 * core.NS), speed=0))
    except ValueError as exc:
        assert "capture order" in str(exc)
    else:
        raise AssertionError("expected an arrival inversion")
    assert list(archive.query(*args, 0, 5 * core.NS)) == expected

    def manual(a, b, t):
        return [p for p in archive.query(*args, a, t+1) if a <= p["t_ns"] < b]

    def sdk(a, b, t):
        return list(archive.replay_window(*args, a, b, as_of_ns=t))

    cases = []
    for i in range(1, 41):
        t = i * 100_000_000
        a, b = max(0, t-300_000_000), t+1
        cases.append(((a, b, t), [p for p in expected if a <= p["t_ns"] < b and p["received_ns"] <= t]))
    results["capture_only_mismatches"] = sum(
        list(archive.query(*args, a, b, clock="capture")) != sorted(ref, key=lambda p: (p["t_ns"], p["stream"], p["n"]))
        for (a, b, _), ref in cases)
    methods = [manual]
    if hasattr(archive, "replay_window"):
        methods.append(sdk)
        cancel = threading.Event()
        player = archive.replay_window(*args, 0, core.NS, as_of_ns=core.NS,
                                       stream="encoder", speed=.001, cancel=cancel)
        next(player)
        timer = threading.Timer(.05, cancel.set)
        timer.start()
        start = time.perf_counter()
        try:
            assert list(player) == []
        finally:
            timer.join()
        results["cancel_ms"] = round(1000 * (time.perf_counter() - start), 2)
        assert results["cancel_ms"] < 2000
    for method in methods:
        results[method.__name__] = dict(ms=[], peak=0)
        assert method(*cases[0][0]) == cases[0][1]
    for order in (methods, methods[::-1]):
        for method in order:
            m = results[method.__name__]
            for params, ref in cases:
                start = time.perf_counter_ns()
                data = method(*params)
                m["ms"].append((time.perf_counter_ns()-start)/1e6)
                assert data == ref
    for method in methods:
        m = results[method.__name__]
        tracemalloc.start()
        for params, ref in cases:
            assert method(*params) == ref
        m["peak"] = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        m["median"] = statistics.median(m["ms"])
        m["p95"] = sorted(m["ms"])[75]
print(json.dumps(results))
