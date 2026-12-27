"""Independent, sensor-free Kinet/1 CSV generator. SPDX-License-Identifier: MIT."""

import argparse
import base64
import csv
import io
import math
from pathlib import Path

COLUMNS = ("schema", "source", "stream", "device", "clock", "origin_ns", "drift_ppm",
           "frame", "seq", "n", "source_ns", "received_ns", "flags",
           "x", "y", "vx", "vy", "ax", "ay", "cx", "cy", "battery", "gray8")
# Rate in Hz, calibration offset in ns, drift in ppm, observation transport in ns.
PROFILE = {
    "encoder": (20, 310_000_000, 0, 0),
    "imu": (40, 125_000_000, 27, 3_000_000),
    "vision": (10, 177_000_000, -50, 9_000_000),
    "telemetry": (4, 202_000_000, 15, 12_000_000),
}


def measure(stream, index, tick):
    t = tick / 1e9
    w = 1.21 + index * .13
    angle = w * t + index * .36
    radius = .68 + index * .08
    x = radius * math.sin(angle)
    y = .46 * math.sin(2 * angle)
    if stream == "encoder":
        return dict(x=x, y=y, vx=radius*w*math.cos(angle), vy=.92*w*math.cos(2*angle))
    if stream == "imu":
        return dict(ax=-x*w*w, ay=-4*y*w*w)
    if stream == "vision":
        u, v = 15.5 + 10*x, 11.5 - 10*y
        pixels = bytes(12 + max(0, round(225 - 44*((c-u)**2 + (r-v)**2)))
                       for r in range(24) for c in range(32))
        return dict(cx=x, cy=y, gray8="b64:" + base64.b64encode(pixels).decode("ascii"))
    return dict(battery=90 - t * .1 - index)


def rows():
    """Yield raw observations together with simulation-only ground truth."""
    for index in range(5):
        packets = []
        for stream, (hz, offset, ppm, latency) in PROFILE.items():
            for n in range(4 * hz + 1):
                if stream == "imu" and n in (39, 40):
                    continue
                tick = n * 1_000_000_000 // hz
                source = offset + (tick * (1_000_000 + ppm) + 500_000) // 1_000_000
                sample = measure(stream, index, tick)
                packets.append(({
                    "schema": "kinet.recording/1", "source": "synthetic", "stream": stream,
                    "device": f"sample.{stream}", "clock": f"{stream}.clock",
                    "origin_ns": offset, "drift_ppm": ppm,
                    "frame": "base_link" if stream == "telemetry" else "world_xy",
                    "seq": f"F{index + 1:02}", "n": n, "source_ns": source,
                    "received_ns": tick + latency, "flags": "",
                    **{k: round(v, 6) if isinstance(v, float) else v for k, v in sample.items()},
                }, tick))
        yield from sorted(packets, key=lambda pair: (pair[0]["received_ns"], pair[0]["stream"]))


def generate():
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    for packet, _ in rows():
        writer.writerow(packet)
    return text.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new UTF-8 CSV file")
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8", newline="") as f:
        f.write(generate())
