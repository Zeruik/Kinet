"""Single-sequence timing audit. Never export signal values or annotation text."""
from collections import Counter
import hashlib
import struct
import zlib

from . import core
from .workspace import HZ

ANGLE = """schema,sequence,clock_domain,epoch,provenance,kind,capture_ms,predictor_visible_ms,angle_deg,quality
causal.angle/1,turn-01,sim.reference,0,synthetic,observation,980,985,20,valid
causal.angle/1,turn-01,sim.reference,0,synthetic,observation,990,1008,24,late
causal.angle/1,turn-01,sim.reference,0,synthetic,observation,995,,,unknown
causal.angle/1,turn-01,sim.reference,0,synthetic,prediction,1000,1000,,decision
causal.angle/1,turn-01,sim.reference,0,synthetic,target,1010,1010,24,truth
"""


def groups(ws, seq):
    try:
        data = ws.data
    except ValueError:
        # A timing review remains useful even for rejected learning inputs.
        return {"basis": "unassigned", "partition": "unassigned", "peers": None}
    subjects = data.get("subjects")
    members = subjects or {s: s for s in ws.by_seq}
    parts = data["split"]
    train, test = ({members[s] for s in parts[k]} for k in ("train", "test"))
    if train & test or set(parts["train"] + parts["test"]) != set(members):
        raise ValueError("Overlapping or incomplete groups.")
    return {"basis": "subject" if subjects else "sequence",
            "partition": "train" if seq in parts["train"] else "test",
            "peers": sum(s == members[seq] for s in members.values()),
            "train_groups": len(train), "test_groups": len(test), "overlap": 0}


def _probe(events):
    # RVR1 permits only a Celsius stream. Reproduce timing with a constant probe.
    stamps = sorted(p["received_ns"] for p in events if p["stream"] == "encoder")
    if not stamps:
        return None, None
    data = bytearray(struct.pack("<4sII", b"RVR1", 48, len(stamps)))
    data.extend(struct.pack("<I", zlib.crc32(data)))
    for i, stamp in enumerate(stamps, 1):
        frame = struct.pack("<4sBBBBIQQdd", b"ROVE", 1, 0, 1, 0, 48, i,
                            stamp - stamps[0], 20.0, 0.0)
        data.extend(frame)
        data.extend(struct.pack("<I", zlib.crc32(frame)))
    return bytes(data), {"schema": "RVR1", "origin_ns": stamps[0], "count": len(stamps),
                         "stream": "encoder", "constant_celsius": 20,
                         "sha256": hashlib.sha256(data).hexdigest()}


def report(ws, seq, *, binary=False):
    if ws.recording["source"] != "synthetic":
        raise ValueError("Only synthetic recordings support this export.")
    frames = ws.group(seq)
    events = [p for p in ws.events if p["seq"] == seq]
    probe, ref = _probe(events)
    if binary:
        if probe is None:
            raise ValueError("No encoder arrivals.")
        return probe
    stats = {}
    ticks = core.NS // HZ
    for stream in core.UNITS:
        packets = [p for p in events if p["stream"] == stream]
        delays = sorted(p["received_ns"] - p["t_ns"] for p in packets)
        flags = Counter(k for p in packets for k in p["flags"])
        stats[stream] = {
            "packets": len(packets), "out_of_order": flags["late"],
            "gaps": flags["gap"], "invalid": flags["invalid"],
            "missing_ticks": sum("missing:" + stream in f["flags"] for f in frames),
            "stale_ticks": sum("stale:" + stream in f["flags"] for f in frames),
            "unusable_ticks": sum(f["latest_n"][stream] is None for f in frames),
            "past_first_tick": sum(p["received_ns"] > (p["t_ns"] + ticks - 1) // ticks * ticks
                                   for p in packets),
            "after_grid": sum(p["received_ns"] > frames[-1]["t_ns"] for p in packets),
            "delay_p95_ns": delays[(95 * len(delays) - 1) // 100] if delays else None,
        }
    return {"schema": "kinet.quality/1", "source_id": ws.source_id,
            "provenance": "synthetic", "sequence": seq, "hz": HZ, "ticks": len(frames),
            "clock_map": {k: {f: meta[f] for f in ("clock", "origin_ns", "drift_ppm")}
                          for k, meta in ws.recording["streams"].items()},
            "visibility": "received_ns", "streams": stats, "groups": groups(ws, seq),
            "revision": ws.revision,
            "labels": [{"start_ns": a["start_ns"], "end_ns": a["end_ns"]}
                       for a in ws.labels if a["seq"] == seq],
            "probe": ref,
            "events": [{"stream": p["stream"], "n": p["n"], "clock": p["clock"],
                        "source_ns": p["source_ns"], "capture_ns": p["t_ns"],
                        "predictor_visible_ns": p["received_ns"], "flags": p["flags"]}
                       for p in events]}
