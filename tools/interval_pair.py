"""Rebuild one sealed decision and match the newest confirmed vision sample to an IMU."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kinet import clock_window

UNITS = {"imu": {"ax": "m/s^2", "ay": "m/s^2"}, "vision": {"cx": "m", "cy": "m"}}


def _bounds(a, b):
    lo, hi = a["capture_ns"]
    x, y = b["capture_ns"]
    return [max(0, lo-y, x-hi), max(hi-x, y-lo)]


def match(root, catalog, *, catalog_sha256, as_of_ns, max_skew_ns):
    """Accept only original segments certified by an independently pinned catalog."""
    if type(max_skew_ns) is not int or not 0 <= max_skew_ns <= 2**53-1:
        raise ValueError("invalid maximum skew")
    w, state = clock_window.recover(root, catalog, catalog_sha256=catalog_sha256, as_of_ns=as_of_ns)
    return _select(w, state, max_skew_ns)


def _select(w, state, max_skew_ns):
    streams = json.loads(state)["identity"]["streams"]
    if set(streams) != set(UNITS) or any(
            s["units"] != UNITS[key] or s["frame"] != "world_xy" for key, s in streams.items()):
        raise ValueError("unsupported stream profile")
    groups = {key: [r for r in w["rows"] if r["stream"] == key] for key in UNITS}
    report = {k: w[k] for k in ("run_id", "seq", "reference", "epoch", "predictor", "as_of_ns")}
    report.update(schema="kinet.interval-pair/1", checkpoint_sha256=sha256(state).hexdigest(),
                  max_skew_ns=max_skew_ns, counts={k: len(v) for k, v in groups.items()},
                  skew_ns=None, latest_skew_ns=None, pair=None, candidate=None)
    if not all(groups.values()):
        report["status"] = "missing_confirmed"
        return report
    anchor = max(groups["vision"], key=lambda r: r["n"])
    latest = max(groups["imu"], key=lambda r: r["n"])
    report["latest_skew_ns"] = _bounds(anchor, latest)
    # If no guaranteed match exists, distinguish a possible pair from a definite miss.
    ranked = []
    for r in groups["imu"]:
        low, high = _bounds(anchor, r)
        tier = 0 if high <= max_skew_ns else 1 if low <= max_skew_ns else 2
        ranked.append((tier, high, -r["n"], low, r))
    tier, high, _, low, chosen = min(ranked, key=lambda entry: entry[:3])
    report.update(status=("matched", "uncertain", "outside")[tier], skew_ns=[low, high],
                  candidate={"imu": chosen["n"], "vision": anchor["n"]})
    if tier == 0:
        report["pair"] = dict(imu=chosen, vision=anchor)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("pin")
    parser.add_argument("decision", type=int)
    parser.add_argument("tolerance", type=int)
    args = parser.parse_args()
    try:
        with args.catalog.open("rb") as source:
            data = source.read(clock_window.LIMIT + 1)
        result = match(args.root, data, catalog_sha256=args.pin,
                       as_of_ns=args.decision, max_skew_ns=args.tolerance)
        sys.stdout.buffer.write(json.dumps(result, allow_nan=False).encode("utf-8") + b"\n")
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error):
        parser.error("invalid archive, catalog, decision or tolerance")
