"""MIT synthetic fixture. Write a SenML Pack and separate predictor observations."""
import hashlib
import json
from pathlib import Path
import sys

# One POSIX second boundary. The adjacent ns deliberately collapse in a float.
RAW = b"""[
  {"bver":10,"bn":"room:","bt":1735689600,"bu":"Cel","n":"air","t":0,"v":21.375},
  {"bn":"desk:","bu":"m/s2","n":"ax","t":0.000000001,"v":0.125},
  {"n":"ay","t":0.000000001,"v":-0.25},
  {"n":"ay","t":0.010000001,"v":0.375},
  {"n":"ax","t":0.010000001,"v":-0.5},
  {"n":"ax","t":0.020000001,"v":1.5},
  {"n":"ay","t":0.020000001,"v":1.125},
  {"bn":"room:","n":"air","t":0.5,"u":"Cel","v":21.5},
  {"bn":"desk:","n":"ax","t":0.510000001,"v":0.75},
  {"n":"ay","t":0.510000001,"v":-0.5},
  {"bn":"room:","bu":"%RH","n":"humidity","t":0.04,"v":47.25},
  {"n":"humidity","t":0.52,"v":47.375}
]
"""
ORIGIN = 1735689600000000000


def evidence():
    rows = [(7, 4, 5), (10, 2, 6), (10, 2, 6), (11, 12, 35), (11, 12, 35),
            (12, 22, 24), (12, 22, 24), (8, 501, None), (14, 512, 515), (14, 512, None),
            (21, 44, 46), (22, 524, 530)]

    def ns(ms):
        return None if ms is None else str(ORIGIN + ms * 1_000_000)

    return dict(schema="kinet.senml-timing/1", source_sha256=hashlib.sha256(RAW).hexdigest(),
                clock="posix", origin_ns=str(ORIGIN), predictor="test",
                records=[[n, ns(rx), ns(vis)] for n, rx, vis in rows])


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=False)
    (folder / "room.json").write_bytes(RAW)
    (folder / "timing.json").write_bytes(json.dumps(evidence(), indent=2).encode())
