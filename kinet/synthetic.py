"""Reproducible asynchronous motion traces, using no device interfaces."""

import base64
import math
import random

from . import core

# Samples/s, local clock origin in ns, oscillator error in ppm.
_SENSORS = {
    "encoder": (40, 120_000_000, 31),
    "imu": (80, 250_000_000, -46),
    "vision": (10, 40_000_000, 120),
    "telemetry": (4, 80_000_000, -18),
}


def _motion(t: float, params: tuple) -> tuple:
    """Smooth independent episodes with analytic first and second derivatives."""
    a, b, w, phase, skew, direction = params
    theta = direction * w * t + phase
    p, q = 2 * theta + skew, theta + skew
    x = a * math.cos(theta) + 0.12 * math.cos(p)
    y = b * math.sin(q) + 0.10 * math.sin(p)
    vx = direction * w * (-a * math.sin(theta) - 0.24 * math.sin(p))
    vy = direction * w * (b * math.cos(q) + 0.20 * math.cos(p))
    ax = -(w ** 2) * (a * math.cos(theta) + 0.48 * math.cos(p))
    ay = -(w ** 2) * (b * math.sin(q) + 0.40 * math.sin(p))
    return x, y, vx, vy, ax, ay


def _vision(x: float, y: float) -> dict:
    """Render a moving target on a grid and estimate its centroid from pixels."""
    u, v = 15.5 + x * 10, 11.5 - y * 10
    image = bytearray()
    sx = sy = mass = 0
    for row in range(core.HEIGHT):
        for col in range(core.WIDTH):
            radius2 = (col - u) ** 2 + (row - v) ** 2
            signal = max(0, round(225 - 58 * radius2))
            image.append(signal + (20 if row % 4 == 0 or col % 4 == 0 else 9))
            mass += signal
            sx += col * signal
            sy += row * signal
    return {
        "cx": round((sx / mass - 15.5) / 10, 6),
        "cy": round((11.5 - sy / mass) / 10, 6),
        "gray8": base64.b64encode(image).decode("ascii"),
    }


def _sample(stream: str, t: float, params: tuple, index: int) -> dict:
    x, y, vx, vy, ax, ay = _motion(t, params)
    if stream == "encoder":
        return {k: round(v, 6) for k, v in zip(("x", "y", "vx", "vy"), (x, y, vx, vy))}
    if stream == "imu":
        return {
            "ax": round(ax + 0.008 * math.sin(26 * t + index), 6),
            "ay": round(ay + 0.008 * math.cos(29 * t + index), 6),
        }
    if stream == "vision":
        return _vision(x, y)
    return {"battery": round(97 - index % 7 - 0.12 * t, 3)}


def _timing(stream: str, n: int, index: int, rng: random.Random) -> tuple:
    """Return sample jitter, transport latency and source quality flags."""
    if stream == "encoder":
        return (rng.randint(-800_000, 800_000) if n % 2 else 0), 0, []
    if stream == "imu":
        delay = 19_000_000 if n == 287 + index % 5 else rng.randint(500_000, 2_000_000)
        return rng.randint(-400_000, 400_000), delay, []
    if stream == "vision":
        flags = ["invalid"] if n == 42 and index % 3 == 1 else []
        return rng.randint(-2_000_000, 2_000_000), rng.randint(7_000_000, 16_000_000), flags
    flags = ["suspect"] if n == 8 else []
    return rng.randint(-3_000_000, 3_000_000), 3_000_000, flags


def generate(seed: int = 42, sequences: int = 10, seconds: float = 6) -> dict:
    """Create independent simulated episodes with known clocks and packet loss."""
    core._integer(seed, "seed", -(2**63), 2**63 - 1)
    core._integer(sequences, "sequences", 1, core.MAX_SEQUENCES)
    if type(seconds) not in (float, int) or not 0.05 <= seconds <= 300:
        raise ValueError("Use a duration from 0.05 to 300 seconds per sequence")
    end_ns = round(seconds * core.NS)
    count = sum(1 + end_ns * rate // core.NS for rate, _, _ in _SENSORS.values())
    if count * sequences > core.MAX_EVENTS:
        raise ValueError("Too many synthetic events. Reduce sequence count or duration")
    streams = {
        name: {
            "device": f"sim.{name}", "clock": f"{name}.local",
            "origin_ns": origin, "drift_ppm": drift,
            "frame": core.FRAMES[name], "units": core.UNITS[name].copy(),
        }
        for name, (_, origin, drift) in _SENSORS.items()
    }
    packets = []
    for index in range(sequences):
        seq = f"S{index + 1:03d}"
        rng = random.Random(f"kinet/1:{seed}:{seq}")
        params = (
            rng.uniform(0.69, 1.16), rng.uniform(0.52, 0.82),
            rng.uniform(1.0, 1.9), rng.uniform(-math.pi, math.pi),
            rng.uniform(-0.36, 0.36), rng.choice((-1, 1)),
        )
        for stream, (rate, origin, drift) in _SENSORS.items():
            timing = random.Random(f"kinet/1:{seed}:{seq}:{stream}")
            for n in range(1 + end_ns * rate // core.NS):
                jitter, delay, flags = _timing(stream, n, index, timing)
                if stream == "imu" and 162 <= n - index % 9 <= 166:
                    continue  # a short outage
                if stream == "vision" and n == 31 + index % 5:
                    continue  # one frame lost
                nominal = n * core.NS // rate
                tick = nominal + jitter if 0 < nominal < end_ns else nominal
                if tick > end_ns:
                    continue
                local = origin + (tick * (1_000_000 + drift) + 500_000) // 1_000_000
                packet = {
                    "seq": seq, "stream": stream, "n": n, "source_ns": local,
                    "received_ns": max(0, tick + delay), "flags": flags,
                    "values": _sample(stream, tick / core.NS, params, index),
                }
                # Rounding a slow oscillator twice can shift one nanosecond.
                packet["received_ns"] = max(packet["received_ns"], core._tick(packet, streams[stream]))
                packets.append(packet)
    packets.sort(key=core._arrival)
    recording = {"schema": core.SCHEMA, "source": "synthetic", "streams": streams, "events": packets}
    core.validate(recording)
    return recording
