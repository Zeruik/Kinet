"""Timing exercise and consumer boundaries."""
import json
from pathlib import Path
import unittest

from examples.readback import probe
from kinet import core, quality
from kinet.workspace import Workspace
from kinet.server import Session


class Quality(unittest.TestCase):
    def setUp(self):
        fixture = Path(__file__).resolve().parents[1] / "examples" / "figure-eight.csv"
        self.rec = core.loads(fixture.read_text(encoding="utf8"), "csv")

    def test_review_reflects_real_split_and_filters_intervals(self):
        ws = Workspace(self.rec)
        manifest = ws.group_file()
        for seq in ("F01", "F02"):
            manifest["subjects"][seq] = "PrivateGroup"
        ws.assign_groups(manifest)
        labels = [dict(seq=s, start_ns=0, end_ns=100000000, text="PrivateText")
                  for s in ("F01", "F02")]
        ws.replace_labels({**ws.label_file(), "labels": labels}, 0)
        parts = {}
        for seq in ws.by_seq:
            r = quality.report(ws, seq)
            self.assertNotIn("Private", json.dumps(r))
            self.assertEqual(len(r["labels"]), int(seq in ("F01", "F02")))
            parts[seq] = r["groups"]["partition"]
            self.assertIn(seq, ws.data["split"][parts[seq]])
        self.assertEqual({"train", "test"}, set(parts.values()))
        self.assertEqual(parts["F01"], parts["F02"])

    def test_visibility_boundary_reordering_and_rejected_split(self):
        rows = [p for p in self.rec["events"] if p["seq"] == "F01" and
                p["stream"] == "encoder" and p["n"] < 4]
        rows.sort(key=lambda p: p["n"])
        rows[1]["received_ns"] = 100000001
        rows[3]["received_ns"] += 1
        ws = Workspace({**self.rec, "events": rows})
        r = quality.report(ws, "F01")
        self.assertEqual(r["groups"]["partition"], "unassigned")
        self.assertEqual(r["streams"]["imu"]["missing_ticks"], 4)
        self.assertIsNone(r["streams"]["imu"]["delay_p95_ns"])
        e = r["streams"]["encoder"]
        self.assertEqual([e[k] for k in ("past_first_tick", "after_grid", "out_of_order", "gaps")],
                         [2, 1, 1, 1])
        self.assertEqual([f["latest_n"]["encoder"] for f in ws.frames], [0, 0, 2, 2])

    def test_refuse_stale_or_non_synthetic(self):
        for source, rev, gen in [("synthetic", 1, 0), ("synthetic", 0, 1), ("import", 0, 0)]:
            session = Session({**self.rec, "source": source})
            before = session.ws.json
            for item in ("quality", "angle", "probe"):
                with self.assertRaises(ValueError):
                    session.request("export", dict(item=item, seq="F01", revision=rev, generation=gen))
            self.assertEqual(session.ws.json, before)

    def test_probe_crc_truncation_trailing_and_missing(self):
        ws = Workspace(self.rec)
        stamps = [p["received_ns"] for p in ws.events if p["seq"] == "F01"
                  and p["stream"] == "encoder"]
        data = quality.report(ws, "F01", binary=True)
        probe(data, stamps)
        for bad in [data[:-1], data + b"x", data[:12] + bytes(4) + data[16:],
                    data[:-1] + bytes([data[-1] ^ 1])]:
            with self.assertRaises(ValueError):
                probe(bad, stamps)
        partial = Workspace({**self.rec, "events": [p for p in self.rec["events"]
                                                   if p["stream"] == "imu"]})
        self.assertIsNone(quality.report(partial, "F01")["probe"])
        with self.assertRaises(ValueError):
            quality.report(partial, "F01", binary=True)
