"""Independent rational half-plane intersections and offline delivery checks."""

from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import unittest

from examples.clock_window import MS, local, raw, sample
from kinet import clock_window, clocks, core


def envelope(rows, stamp):
    # Direct enumeration in absolute coordinates, without Kinet's slope reduction.
    # Each triple represents a*slope + b*offset <= c.
    planes = [(999500, 0, MS), (-1000500, 0, -MS)]
    for r in rows:
        x, y, u = r["source_ns"], r["reference_ns"], r["uncertainty_ns"]
        planes.extend([(x, 1, min(y + u, r["received_ns"])), (-x, -1, -max(0, y - u))])
    values = []
    for (a, b, c), (d, e, f) in combinations(planes, 2):
        det = a * e - d * b
        if det:
            slope = Fraction(c * e - b * f, det)
            offset = Fraction(a * f - c * d, det)
            if all(x * slope + y * offset <= z for x, y, z in planes):
                values.append(stamp * slope + offset)
    return [min(values).__floor__(), max(values).__ceil__()]


class ClockWindow(unittest.TestCase):
    def setUp(self):
        self.data, (self.doc, self.restart) = sample()

    def evaluate(self, now=2500 * MS, audit=False, **options):
        args = dict(evidence_sha256=sha256(raw(self.doc)).hexdigest(), as_of_ns=now,
                    seq="first", predictor="pose", epoch=0, audit=audit)
        args.update(options)
        return clock_window.window(raw(self.data), raw(self.doc), **args)

    def test_three_domains_independent_bounds(self):
        rows = self.evaluate(audit=True)["rows"]
        self.assertEqual([r["status"] for r in rows], [
            "age_limit", "confirmed", "visible_future", "age_limit", "confirmed",
            "uncertain_cutoff", "visible_unknown"])
        self.assertEqual([r["stream"] for r in self.evaluate()["rows"]], ["imu", "vision"])
        for r in rows:
            self.assertNotIn("values", r)
            for name, domain, stamp in (("capture_ns", r["device"], r["source_ns"]),
                                       ("ready_ns", "queue", r["processor_ready_ns"]),
                                       ("visible_ns", "queue", r["processor_visible_ns"])):
                if stamp is not None:
                    anchors = [a for a in self.doc["anchors"]
                               if a["device"] == domain and a["received_ns"] <= 2500 * MS]
                    self.assertEqual(r[name], envelope(anchors, stamp))
        edge = rows[5]["visible_ns"][1]
        self.assertEqual(edge, 2500130000)
        self.assertEqual(len(self.evaluate(edge-1)["rows"]), 2)
        self.assertEqual(len(self.evaluate(edge)["rows"]), 3)

    def test_old_capture_tick_does_not_establish_delivery(self):
        cal = clocks.Calibrator()
        for a in self.doc["anchors"]:
            if a["device"] == "camera" and a["received_ns"] <= 2500 * MS:
                cal.push(a)
        header = dict(device="camera", clock="osc-v", stream="vision", epoch=0)
        cal.push(dict(**header, kind="event", received_ns=2430 * MS, n=2,
                      source_ns=local("vision", 2420), ordinal=12))
        self.assertEqual(cal.push(dict(**header, kind="tick", ordinal=13,
                                       received_ns=2500 * MS))["reason"], "eligible")
        self.assertEqual(self.evaluate(audit=True)["rows"][5]["status"], "uncertain_cutoff")

    def test_future_values_and_late_anchors(self):
        before = raw(self.evaluate())
        after = raw(self.evaluate(2501 * MS))
        self.data["events"][2]["values"]["cx"] = 77
        self.doc["recording_sha256"] = sha256(raw(self.data)).hexdigest()
        self.doc["anchors"][-1]["reference_ns"] -= 90 * MS
        self.assertEqual(raw(self.evaluate()), before)
        self.assertNotEqual(raw(self.evaluate(2501 * MS)), after)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            self.evaluate(2602 * MS)

    def test_missing_evidence_cannot_be_repaired_from_reception(self):
        self.doc["receipts"].pop(1)
        self.assertEqual(len(self.evaluate()["rows"]), 1)
        self.doc["anchors"] = [r for r in self.doc["anchors"] if r["device"] != "queue"]
        self.assertEqual(self.evaluate()["rows"], [])
        self.assertEqual(self.evaluate(audit=True)["rows"][1]["status"], "ready_no_anchor")

    def test_restarts_and_binding(self):
        with self.assertRaisesRegex(ValueError, "digest"):
            self.evaluate(evidence_sha256="0" * 64)
        for change in (dict(epoch=1), dict(predictor="other"), dict(seq="restart")):
            with self.assertRaisesRegex(ValueError, "Wrong"):
                self.evaluate(**change)
        self.doc = self.restart
        result = self.evaluate(seq="restart", epoch=1)
        self.assertEqual(result["rows"][0]["values"]["ax"], 11)
        self.doc["receipts"][0]["epoch"] = 0
        with self.assertRaisesRegex(ValueError, "retired"):
            self.evaluate(seq="restart", epoch=1)
        self.doc["anchors"][0]["epoch"] = 0
        with self.assertRaisesRegex(ValueError, "epoch"):
            self.evaluate(seq="restart", epoch=1)

    def test_units_order_and_failure(self):
        for key, value in (("unit", "us"), ("epoch", False), ("recording_sha256", "0" * 64)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.doc[key] = value
                self.evaluate()
            self.setUp()
        self.doc["receipts"][1]["ready_ns"] = local("processor", 2380)
        self.assertEqual(self.evaluate(audit=True)["rows"][4]["status"], "uncertain_order")
        self.doc["receipts"][1]["visible_ns"] = 1
        with self.assertRaisesRegex(ValueError, "completion"):
            self.evaluate()

    def test_csv_rebinding(self):
        expected = self.evaluate()
        csv = core.dumps(self.data, "csv").encode()
        self.doc["recording_sha256"] = sha256(csv).hexdigest()
        result = clock_window.window(csv, raw(self.doc), kind="csv",
                                     evidence_sha256=sha256(raw(self.doc)).hexdigest(),
                                     seq="first", predictor="pose", epoch=0, as_of_ns=2500 * MS)
        self.assertEqual(expected, result)
