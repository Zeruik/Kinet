"""Generate two Kinet/1 segments with asynchronous clocks, no equipment or dependencies."""

import argparse
import hashlib
import json
from pathlib import Path

MS = 1_000_000
DOMAINS = {"imu": ("inertial", "osc-i", -200, 3),
           "vision": ("camera", "osc-v", 250, 7),
           "processor": ("queue", "osc-p", 100, 11)}


def local(name, ms):
    _, _, ppm, origin = DOMAINS[name]
    return ms * (MS + ppm) + origin * MS


def raw(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def sample():
    streams = {}
    for stream, units in (("imu", dict(ax="m/s^2", ay="m/s^2")), ("vision", dict(cx="m", cy="m"))):
        device, clock, ppm, offset = DOMAINS[stream]
        streams[stream] = dict(device=device, clock=clock, origin_ns=offset * MS,
                               drift_ppm=ppm, frame="world_xy", units=units)
    recording = dict(schema="kinet.recording/1", source="synthetic", streams=streams, events=[])
    proofs = []
    for epoch, seq in enumerate(("first", "restart")):
        anchors, receipts = [], []
        for domain, (device, clock, _, _) in DOMAINS.items():
            for index, ms in enumerate((200, 1200, 2200, 2600)):
                anchors.append(dict(kind="anchor", device=device, clock=clock, epoch=epoch,
                                    ordinal=len(anchors), id=f"{domain}-{epoch}-{index}",
                                    source_ns=local(domain, ms), reference_ns=ms * MS,
                                    uncertainty_ns=100_000, received_ns=(ms + 2) * MS))
        # Reference times below are simulation inputs. Export only local stamps and host reception.
        for stream, n, cap, rx, ready, visible in (
                ("vision", 0, 2310, 2315, 2320, 2325),
                ("vision", 1, 2370, 2380, 2400, 2450),
                ("vision", 2, 2420, 2430, 2460, 2500),
                ("vision", 3, 2430, 2440, 2480, None),
                ("imu", 0, 2465, 2467, 2470, 2472),
                ("imu", 1, 2480, 2482, 2484, 2487),
                ("imu", 2, 2490, 2493, 2495, 2503)):
            values = (dict(ax=n + epoch * 10, ay=0.2) if stream == "imu"
                      else dict(cx=n + epoch * 10, cy=0.4))
            recording["events"].append(dict(seq=seq, stream=stream, n=n, source_ns=local(stream, cap),
                                            received_ns=rx * MS, flags=[], values=values))
            receipts.append(dict(stream=stream, n=n, epoch=epoch, ready_ns=local("processor", ready),
                                 visible_ns=None if visible is None else local("processor", visible)))
        proofs.append(dict(schema="kinet.clock-evidence/1", unit="ns", reference="trial-host",
                           seq=seq, epoch=epoch, predictor="pose",
                           processor=dict(device="queue", clock="osc-p"),
                           anchors=anchors, receipts=receipts))
    for proof in proofs:
        proof["recording_sha256"] = hashlib.sha256(raw(recording)).hexdigest()
    return recording, proofs


def generate(dest):
    recording, proofs = sample()
    dest.mkdir()
    for name, obj in [("signals", recording), *((e["seq"], e) for e in proofs)]:
        with (dest / (name + ".json")).open("xb") as handle:
            handle.write(raw(obj))
        print(name, hashlib.sha256(raw(obj)).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path, help="new output directory")
    generate(parser.parse_args().dest)
