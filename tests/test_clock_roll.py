from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from examples.clock_window import MS, sample, raw, local
from kinet import clock_window, inbox


def pin(data):
    return sha256(data).hexdigest()


class Rolling(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.number = 0
        self.first = self.step(2490, [(5, 2489), (3, 2488)])
        self.window, self.state = clock_window.roll(**self.first)

    def step(self, tick, items, previous=None, mutate=None):
        self.number += 1
        box = self.root / str(self.number)
        record, (proof, _) = sample()
        del proof["recording_sha256"]
        if mutate:
            mutate(record, proof)
        prev = pin(previous) if previous else None
        start = inbox.create(box)
        batch = dict(schema=inbox.SCHEMA, previous=start["head"], seq="first",
                     run_id="study", predictor="pose", streams=record["streams"],
                     as_of_ns=tick*MS, deliveries=[[t*MS, record["events"][i]] for i, t in items])
        receipt = inbox.commit(box, batch)["receipt"]
        proof.update(schema="kinet.clock-roll/1", run_id="study", receipt=receipt,
                     previous=prev, receipts=[dict(proof["receipts"][i], known_ns=t*MS)
                                              for i, t in items])
        return dict(path=box, receipt=receipt, seq="first", epoch=0, predictor="pose",
                    as_of_ns=tick*MS, evidence=raw(proof), evidence_sha256=pin(raw(proof)),
                    previous=previous, previous_sha256=prev)

    def test_expiry_and_recovery(self):
        self.assertEqual(len(self.window["rows"]), 1)
        quiet = self.step(2514, [], self.state)
        view, saved = clock_window.roll(**quiet)
        self.assertEqual(view["rows"], self.window["rows"])
        self.assertEqual(clock_window.roll(**quiet)[1], saved)
        expired = self.step(2515, [], saved)
        self.assertEqual(clock_window.roll(**expired)[0]["rows"], [])
        with self.assertRaisesRegex(ValueError, "digest"):
            clock_window.roll(**dict(quiet, previous=self.state[:-1]))
        with self.assertRaisesRegex(ValueError, "predecessor"):
            clock_window.roll(**dict(expired, previous=self.state, previous_sha256=pin(self.state)))
        self.assertEqual(clock_window.roll(**self.first)[1], self.state)

    def test_conflicting_counters_and_clocks(self):
        def reversal(record, proof):
            record["events"][6]["source_ns"] = local("imu", 2470)

        for args, message in [
                (self.step(2500, [(5, 2498)], self.state), "counter"),
                (self.step(2500, [(3, 2499)], self.state), "counter"),
                (self.step(2505, [(6, 2504)], self.state, reversal), "clock reset"),
                (self.step(2500, [(5, 2489)], self.state), "Delivery behind"),
                (self.step(2490, [], self.state), "cutoffs"),
                (self.step(2500, [], self.state, lambda r, p: p.update(reference="other")), "source")]:
            with self.subTest(reason=message), self.assertRaisesRegex(ValueError, message):
                clock_window.roll(**args)

    def test_new_values_cannot_change_history(self):
        def changed(record, proof):
            record["events"][6]["values"]["ax"] = 88

        a = self.step(2505, [(6, 2504)], self.state)
        b = self.step(2505, [(6, 2504)], self.state, changed)
        first, second = [clock_window.roll(**opts)[0] for opts in (a, b)]
        self.assertEqual(first["rows"][0], second["rows"][0])
        self.assertNotEqual(first["rows"][1], second["rows"][1])
        self.assertEqual(json.loads(self.state)["window"], self.window)
        self.assertEqual(clock_window.roll(**self.first)[1], self.state)
        with patch.object(clock_window, "MAX_ROWS", 1), self.assertRaisesRegex(ValueError, "Active"):
            clock_window.roll(**a)
