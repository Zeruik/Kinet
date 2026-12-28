"""Run an incremental SDK producer and a pipe-only synthetic consumer."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]


def check(condition):
    if not condition:
        raise RuntimeError("Unexpected consumer result")


def consumer():
    # Consumer receives no SDK, archive, queue path or complete fixture.
    total = 0
    for line in sys.stdin.buffer:
        batch = json.loads(line)
        for p in batch["rows"]:
            check(p["t_ns"] <= p["received_ns"] <= p["predictor_visible_ns"] <= batch["cut"])
            total += 1
        print(json.dumps([total, hashlib.sha256(line).hexdigest()]), flush=True)


def trial(path):
    # Use only a trusted local build.
    path = path.resolve(strict=True)
    check(path.suffix == ".pyz" and path.is_relative_to(ROOT))
    sys.path.insert(0, str(path))
    from kinet import archive, core

    meta = dict(device="sim", clock="enc", origin_ns=0, drift_ppm=0,
                frame="world_xy", units=core.UNITS["encoder"].copy())
    gate = archive.DeliveryGate("trial", "A", "model", {"encoder": meta})
    ms = 1_000_000

    def sample(n, captured, received, x):
        return dict(seq="A", stream="encoder", n=n, source_ns=captured*ms,
                    received_ns=received*ms, flags=[], values=dict(x=x, y=0, vx=0, vy=0))

    with subprocess.Popen([sys.executable, "-I", "-B", "-S", __file__, "--consumer"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, close_fds=True) as child:
        timeout = threading.Timer(30, child.kill)
        timeout.start()
        try:
            def release(cut, pairs, expected, total):
                rows = gate.advance(cut*ms, pairs)
                check([p["n"] for p in rows] == expected)
                frame = json.dumps(dict(cut=cut*ms, rows=rows), sort_keys=True).encode() + b"\n"
                child.stdin.write(frame)
                child.stdin.flush()
                check(json.loads(child.stdout.readline()) == [total, hashlib.sha256(frame).hexdigest()])

            first = sample(0, 980, 983, 20)
            release(1000, [(985*ms, first), (None, None)], [0], 1)
            # Generate the next synthetic payload only after the consumer acknowledged the first.
            second = sample(1, 990, 992, 24)
            release(1007, [(None, second), (985*ms, first)], [], 1)
            release(1008, [(1008*ms, second)] * 2, [1], 2)
            release(1008, [(1008*ms, second)], [], 2)
            child.stdin.close()
            check(child.wait(timeout=10) == 0)
        finally:
            timeout.cancel()
            if child.poll() is None:
                child.kill()
    print(sys.platform, "4 frames, 2 deliveries, visibility 985 and 1008 ms, all digests matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--consumer", action="store_true")
    parser.add_argument("app", type=Path, nargs="?")
    args = parser.parse_args()
    if args.consumer:
        consumer()
    elif args.app:
        trial(args.app)
    else:
        parser.error("Provide a trusted project-local Kinet pyz")
