"""Run the four sealed SDK examples. A restarted run reuses matching saved rows."""
from pathlib import Path
import sys

PINS = [
    "a87f873575dbf029992f78c706aa6e2fdbd93e3bca0614ae67b45d0f8db4c0bf",
    "fe29bc1850f306258110204ccac212ae1654a45f4b4ca07e63c01453de9611b8",
    "48a2c2214e63a374706b811a20e55ee26b921db05462a2b6b39379e410adadec",
    "01b966ae4646059d560548b37981cccde9184d7ee4306baefffe2af1e09054a0",
]


def main():
    import argparse
    import json
    import sqlite3
    import subprocess
    base = Path(__file__).resolve().parent
    sys.path.insert(0, str(base))
    import consumer as c
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("--through", choices=range(1, 5), type=int, default=4)
    parser.add_argument("--resume", action="store_true")
    a = parser.parse_args()
    root = a.store.resolve()
    if base == root or base in root.parents:
        parser.error("Choose a separate data directory outside the SDK")
    try:
        c.node_path()
        if not a.resume:
            c.init(a.store)
        for i, pin in enumerate(PINS[:a.through], 1):
            data = c.bounded(base / f"cut-{i}.json", 16 * 1024**2)
            result = c.apply(a.store, data, pin)
            if result["status"] not in ("saved", "duplicate"):
                raise ValueError("unexpected chain")
            checked = c.audit(a.store, data, pin)
            print(json.dumps(dict(index=i, status=result["status"], sha256=checked["output_sha256"],
                                  counters={k: r and r["n"] for k, r in checked["output"]["streams"].items()})),
                  flush=True)
    except (ValueError, TypeError, KeyError, sqlite3.Error, OSError, subprocess.SubprocessError):
        parser.error("Check Node.js 22+, fixture and store. Use --resume only for this demo's existing store.")


if __name__ == "__main__":
    main()
