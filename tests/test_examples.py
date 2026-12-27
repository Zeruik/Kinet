"""Independent CSV producer and its simulation-only clock oracle."""

import hashlib
from pathlib import Path
import unittest

from examples.figure_eight import generate, rows
from kinet import core
from kinet.workspace import Workspace


class PublicExample(unittest.TestCase):
    def test_independent_capture_has_correct_calibration_and_loss(self):
        raw = generate().encode()
        example = Path(__file__).resolve().parents[1] / "examples" / "figure-eight.csv"
        self.assertEqual(raw, example.read_bytes())
        truth = {(p["seq"], p["stream"], p["n"]): tick for p, tick in rows()}
        w = Workspace(core.loads(raw.decode(), "csv"))
        self.assertEqual(len(truth), len(w.events))
        errors = [abs(e["t_ns"] - truth[e["seq"], e["stream"], e["n"]]) for e in w.events]
        self.assertLessEqual(max(errors), 1)
        self.assertEqual(len(w.sequences), 5)
        self.assertEqual(sum("gap" in e["flags"] for e in w.events), 5)
        self.assertEqual(len(w.data["split"]["test"]), 1)
        self.assertGreater(w.training["metrics"]["test_samples"], 0)
        self.assertNotEqual(hashlib.sha256(raw).hexdigest(), w.source_id)
