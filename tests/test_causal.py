import csv
from pathlib import Path
import unittest

from examples.causal import score
from kinet import core


class CausalFixture(unittest.TestCase):
    def test_arrival_before_prediction(self):
        with (Path(__file__).resolve().parents[1] / "examples/causal.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(score(rows), {"visible_error_deg": 4, "leaky_capture_error_deg": 0,
                                       "provenance": "synthetic"})
        self.assertEqual(rows[2]["quality"], "unknown")
        # Use telemetry percentages purely as packet IDs, never convert angles to metres.
        events = [{"seq": r["sequence"], "stream": "telemetry", "n": n,
                   "source_ns": int(r["capture_ms"]) * 10**6,
                   "received_ns": int(r["predictor_visible_ms"]) * 10**6,
                   "values": {"battery": 90 - n}, "flags": []}
                  for n, r in enumerate(rows) if r["kind"] in ("observation", "target")
                  and r["predictor_visible_ms"]]
        meta = dict(device="sim.angle", clock=rows[0]["clock_domain"], origin_ns=0,
                    drift_ppm=0, frame="base_link", units=core.UNITS["telemetry"])
        rec = dict(schema=core.SCHEMA, source="synthetic", streams={"telemetry": meta},
                   events=events[::-1])
        frames = core.align(rec, hz=1000)
        self.assertEqual([frames[i]["latest_n"]["telemetry"] for i in (1000, 1007, 1008)], [0, 0, 1])
        rows[1]["angle_deg"] = "60"
        self.assertEqual(score(rows)["visible_error_deg"], 4)
        rows[0]["predictor_visible_ms"] = ""
        self.assertIsNone(score(rows)["visible_error_deg"])
        rows[1]["epoch"] = "1"
        with self.assertRaises(ValueError):
            score(rows)
