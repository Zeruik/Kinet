"""Synthetic, serial, same-byte Linux I/O control. No OS cache manipulation."""
from collections import Counter
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns as now, thread_time_ns, time_ns
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from layout_trial import archive, check, store, workload


def run(path, resources):
    cases, windows = workload()
    info = archive.create(path, cases, block_events=128)
    check(info["events"] == 3208 and info["blocks"] == 28)
    digest = hashlib.sha256()
    files = {}
    for name in (store.DATA, store.LOG, store.INDEX):
        source = path / name
        data = source.read_bytes()
        digest.update(data)
        fd = os.memfd_create("kinet-control")
        resources.callback(os.close, fd)
        check(os.write(fd, data) == len(data))
        check(os.pread(fd, len(data), 0) == data)
        files[source] = fd
    totals = Counter()

    def timed(fn, name):
        def call(*args, **kwargs):
            start = now()
            try:
                return fn(*args, **kwargs)
            finally:
                totals[name] += now() - start
        return call

    class Stream:
        def __init__(self, file):
            self.file = file
            for name in ("seek", "tell", "read", "readline", "close"):
                setattr(self, name, timed(getattr(file, name), "io"))

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.close()

    real_open = Path.open

    def open_file(source, access):
        check(access == "rb" and source in files)
        if medium == "disk":
            return Stream(real_open(source, access))
        # dup shares offsets. Exactly one reader of each file is active.
        result = os.fdopen(os.dup(files[source]), "rb")
        result.seek(0)
        return Stream(result)

    samples = []
    with ExitStack() as stack:
        for key in ("directory", "regular"):
            stack.enter_context(patch.object(store, key, timed(getattr(store, key), "metadata")))
        stack.enter_context(patch.object(Path, "open", timed(open_file, "open")))
        for i, (args, expected) in enumerate(windows):
            for medium in (("disk", "memfd") if i % 2 == 0 else ("memfd", "disk")):
                for phase in ("switch", "repeat"):
                    totals.clear()
                    before = resource.getrusage(resource.RUSAGE_THREAD)
                    cpu = thread_time_ns()
                    stamp = time_ns() // 1_000_000
                    start = now()
                    result = list(archive.query(path, *args))
                    wall = now() - start
                    used = thread_time_ns() - cpu
                    after = resource.getrusage(resource.RUSAGE_THREAD)
                    check(result == expected)
                    values = (wall, used, totals["metadata"], totals["open"], totals["io"],
                              wall - sum(totals.values()))
                    samples.append([medium, phase, i, *[round(n / 1e6, 4) for n in values],
                                    after.ru_nvcsw - before.ru_nvcsw,
                                    after.ru_nivcsw - before.ru_nivcsw,
                                    after.ru_inblock - before.ru_inblock, stamp])
    return dict(python=platform.python_version(), cpus=len(os.sched_getaffinity(0)),
                load=os.getloadavg()[0], sha256=digest.hexdigest(), samples=samples)


if __name__ == "__main__":
    with TemporaryDirectory(dir=ROOT) as scratch, ExitStack() as resources:
        result = run(Path(scratch) / "archive", resources)
    for name in ("disk", "memfd"):
        for phase in ("switch", "repeat"):
            rows = [s[3:] for s in result["samples"] if s[:2] == [name, phase]]
            print(name, phase, [(round(median(col), 2), round(sorted(col)[18], 2))
                                for col in list(zip(*rows))[:-1]], file=sys.stderr)
    if "--timestamps" not in sys.argv:
        for sample in result["samples"]:
            sample.pop()
    print(json.dumps(result, separators=(",", ":")))
