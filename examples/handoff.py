"""Replay a fixed synthetic handoff against Kinet 0.5.0. See docs/HANDOFF.md."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
MS = 1_000_000
READER = "a4d551711544b35d832bca146a31f049840d8e925e7fbc6e2e088d241f8a5604"
PINS = ("6ef7749259392e2acb5282aaddea10345533c2939a87a492f7f4b7ab09df8b8e",
        "7b681d37710c4c04b1026d5d57876406d29becffcc89f9fed8c4f6ba567f4e92")

# Independent synthetic predictor log. Index by source counter, never CSV row.
# An absent receipt cannot be inferred from capture, reception or completion.
RECEIPTS = {
    ("P1", "S1", "A"): {"imu": (140, 160, 180, 240, 260, 440, 441),
                        "vision": (160, None, 260, 240)},
    ("P1", "S1", "B"): {"imu": (180,), "vision": (None,)},
    ("P1", "S2", "A"): {"imu": (180,), "vision": ()},
    ("P2", "S1", "A"): {"imu": (180, 190), "vision": (190,)},
    ("P3", "S1", "A"): {"imu": (None,), "vision": (160,)},
}


def inputs():
    return tuple((HERE / name).read_bytes() for name in ("observations.csv", "visual.csv"))


def checked(tables, pins=PINS):
    if tuple(hashlib.sha256(data).hexdigest() for data in tables) != pins:
        raise ValueError("Unexpected fixture bytes. Keep both originals.")
    groups = {key: {"imu": {}, "vision": {}} for key in RECEIPTS}
    for stream, data in zip(("imu", "vision"), tables):
        for row in csv.DictReader(io.StringIO(data.decode("utf-8")), strict=True):
            key = row["subject"], row["session"], row["segment"]
            if key not in groups or (row["time_base"], row["time_unit"]) != ("trial", "ms"):
                raise ValueError("Unmapped sequence or clock")
            n = int(row["n"])
            rows = groups[key][stream]
            log = RECEIPTS[key][stream]
            if n in rows or not 0 <= n < len(log):
                raise ValueError("Duplicate or unexpected counter")
            capture, rx, ready = (int(row[f + "_ms"]) for f in ("timestamp", "received", "ready"))
            when = None if row["visible_ms"] == "" else int(row["visible_ms"])
            if not (0 <= capture <= rx <= ready and (when is None or ready <= when)):
                raise ValueError("Inconsistent times")
            if log[n] != when:
                raise ValueError("Predictor log mismatch")
            rows[n] = row
    for key, streams in groups.items():
        for stream, rows in streams.items():
            if len(rows) != len(RECEIPTS[key][stream]):
                raise ValueError("Incomplete sequence")
            times = [int(rows[n]["timestamp_ms"]) for n in range(len(rows))]
            if times != sorted(set(times)):
                raise ValueError("Split clock resets into distinct segments")
    return groups


def packet(seq, stream, n, row):
    values = (dict(ax=float(row["imu_ax_m_s2"]), ay=float(row["imu_ay_m_s2"]))
              if stream == "imu" else dict(cx=float(row["cx_m"]), cy=float(row["cy_m"])))
    return dict(seq=seq, stream=stream, n=n, source_ns=int(row["timestamp_ms"]) * MS,
                received_ns=int(row["received_ms"]) * MS, flags=[], values=values)


def replay(groups, gate_type, age_ms=240):
    if type(age_ms) is not int or age_ms < 0:
        raise ValueError("Expected nonnegative integer age in ms")
    for key, streams in groups.items():
        seq = ".".join(key)
        meta = {
            s: dict(device=s, clock="trial", origin_ns=0, drift_ppm=0,
                    frame="world_xy", units=units)
            for s, units in (("imu", {"ax": "m/s^2", "ay": "m/s^2"}),
                             ("vision", {"cx": "m", "cy": "m"}))
        }
        gate = gate_type("synthetic", seq, "handoff", meta)
        pending = sorted(((when, s, n) for s, log in RECEIPTS[key].items()
                          for n, when in enumerate(log) if when is not None), reverse=True)
        latest = None
        for i in range(len(streams["imu"])):
            tick = int(streams["imu"][i]["timestamp_ms"])
            batch = []
            while pending and pending[-1][0] <= tick:
                when, s, n = pending.pop()
                batch.append((when * MS, packet(seq, s, n, streams[s][n])))
            main = None
            for event in gate.advance(tick * MS, batch):
                if event["stream"] == "vision":
                    if latest is None or latest["t_ns"] < event["t_ns"]:
                        latest = event
                elif event["n"] == i:
                    main = dict(**event["values"], motor_deg=float(streams["imu"][i]["motor_deg"]))
            if main is None:
                continue
            vision = None
            if latest is not None and tick * MS - latest["t_ns"] <= age_ms * MS:
                vision = dict(n=latest["n"], capture_ms=latest["t_ns"] // MS,
                              visible_ms=latest["predictor_visible_ns"] // MS, **latest["values"])
            yield dict(seq=seq, decision_ms=tick, main=main, vision=vision)


def encode(rows):
    return b"".join((json.dumps(row, sort_keys=True, allow_nan=False) + "\n").encode()
                    for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reader", type=Path, help="Original kinet-0.5.0.pyz")
    parser.add_argument("--age-ms", type=int, default=240)
    args = parser.parse_args()
    reader = args.reader.resolve()
    if hashlib.sha256(reader.read_bytes()).hexdigest() != READER:
        parser.error("Expected the original Kinet 0.5.0 reader")
    sys.path.insert(0, str(reader))
    from kinet.archive import DeliveryGate

    try:
        data = encode(replay(checked(inputs()), DeliveryGate, args.age_ms))
    except ValueError as exc:
        parser.error(str(exc))
    sys.stdout.buffer.write(data)


if __name__ == "__main__":
    main()
