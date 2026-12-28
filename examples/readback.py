"""Check the documented F01 exercise independently of Kinet. MIT, TechABJ."""
import csv
import hashlib
import json
from pathlib import Path
import struct
import sys
from zlib import crc32


def check(ok, name):
    if not ok:
        raise ValueError("Mismatch in " + name)


def probe(data, stamps):
    check(0 < len(stamps) <= 100000 and len(data) == 16 + 48 * len(stamps), "length")
    check(struct.unpack_from("<4sIII", data) ==
          (b"RVR1", 48, len(stamps), crc32(data[:12])), "header")
    for n, stamp in enumerate(sorted(stamps), 1):
        pos = 16 + (n - 1) * 48
        frame = data[pos:pos + 48]
        check(struct.unpack("<4sBBBBIQQddI", frame) ==
              (b"ROVE", 1, 0, 1, 0, 48, n, stamp - min(stamps), 20., 0., crc32(frame[:44])),
              f"frame {n}")


def verify(folder):
    here = Path(__file__).parent
    r = json.loads((folder / "kinet-quality.json").read_bytes())
    check((r["schema"], r["sequence"], r["hz"], r["ticks"], r["provenance"], r["visibility"])
          == ("kinet.quality/1", "F01", 20, 81, "synthetic", "received_ns"), "exercise")
    check(r["labels"] == [{"start_ns": 1300000000, "end_ns": 2000000000}], "intervals")
    check(r["groups"] == dict(basis="subject", peers=2, partition="train", overlap=0,
                              train_groups=3, test_groups=1), "holdout")
    with (here / "figure-eight.csv").open(encoding="utf8", newline="") as f:
        rows = [p for p in csv.DictReader(f) if p["seq"] == "F01"]
    actual = {(p["stream"], p["n"]): p for p in r["events"]}
    check(len(rows) == len(actual) == len(r["events"]), "coverage")
    ttl = dict(encoder=60, imu=35, vision=180, telemetry=500)
    step = 50000000
    for stream, limit in ttl.items():
        samples = []
        for p in rows:
            if p["stream"] != stream:
                continue
            source, origin, ppm, visible, n = (int(p[k]) for k in
                ("source_ns", "origin_ns", "drift_ppm", "received_ns", "n"))
            den = 1000000 + ppm
            capture = ((source - origin) * 1000000 + den // 2) // den
            e = actual[stream, n]
            check((e["clock"], e["source_ns"], e["capture_ns"], e["predictor_visible_ns"])
                  == (p["clock"], source, capture, visible), "clock conversion")
            samples.append((visible, capture, n))
        missing = stale = gaps = late = 0
        high = -1
        for _, _, n in sorted(samples):
            gaps += n > high + 1
            late += n < high
            high = max(n, high)
        for tick in range(0, 81 * step, step):
            last = max((c for v, c, _ in samples if v <= tick), default=None)
            if last is None:
                missing += 1
            else:
                stale += tick - last > limit * 1000000
        delays = sorted(v - c for v, c, _ in samples)
        check(r["streams"][stream] == dict(
            packets=len(samples), gaps=gaps, out_of_order=late, invalid=0,
            missing_ticks=missing, stale_ticks=stale, unusable_ticks=missing + stale,
            past_first_tick=sum(v > -(-c // step) * step for v, c, _ in samples),
            after_grid=sum(v > 80 * step for v, _, _ in samples),
            delay_p95_ns=delays[(95 * len(delays) + 99) // 100 - 1]), stream)
        if stream == "encoder":
            data = (folder / "kinet-probe.rvr").read_bytes()
            probe(data, [v for v, _, _ in samples])
            check(hashlib.sha256(data).hexdigest() == r["probe"]["sha256"], "probe digest")
    angle = (folder / "kinet-causal.csv").read_bytes()
    check(angle == (here / "causal.csv").read_bytes(), "angle fixture")
    obs = list(csv.DictReader(angle.decode("ascii").splitlines()))
    decision = int(obs[3]["capture_ms"])
    errors = [abs(float(obs[4]["angle_deg"]) - float(max(
        (p for p in obs[:3] if p["angle_deg"] and int(p[key]) <= decision),
        key=lambda p: int(p["capture_ms"]))["angle_deg"]))
        for key in ("predictor_visible_ms", "capture_ms")]
    check(errors == [4, 0] and obs[2]["quality"] == "unknown", "visibility")
    print(f"Verified {len(rows)} packets, 81 ticks, RVR1 and causal.angle/1 (4 vs 0 deg)")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
