"""Verify historical joins from the public SDK in a fresh local inbox."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.clock_window import MS, raw, sample
from kinet import inbox, clock_window


class Prefix(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "box"
        self.record, (self.doc, _) = sample()
        del self.doc["recording_sha256"]
        self.doc.update(schema="kinet.clock-prefix/1", run_id="sample")
        self.times = self.doc.pop("receipts")
        self.doc["receipts"] = []
        self.head = inbox.create(self.path)["head"]

    def push(self, tick, *items):
        batch = dict(schema=inbox.SCHEMA, previous=self.head, run_id="sample",
                     seq="first", predictor="pose", streams=self.record["streams"],
                     as_of_ns=tick * MS, deliveries=[])
        for stamp, index in items:
            batch["deliveries"].append([stamp, self.record["events"][index]])
        ack = inbox.commit(self.path, batch)
        self.head = self.doc["receipt"] = ack["receipt"]
        self.doc["receipts"].extend(dict(self.times[i], known_ns=stamp) for stamp, i in items)
        proof = raw(self.doc)
        return dict(path=self.path, receipt=self.head, evidence=proof, seq="first",
                    predictor="pose", epoch=0, as_of_ns=tick * MS,
                    evidence_sha256=sha256(proof).hexdigest())

    def test_empty_gap_late_and_expiry(self):
        self.assertEqual(clock_window.prefix(**self.push(2400))["rows"], [])
        first = self.push(2490, (2489 * MS, 5))
        earlier = clock_window.prefix(**first)
        self.assertEqual(earlier["rows"][0]["batch"], 2)
        late = self.push(2499, (2498 * MS, 4))
        self.assertEqual([r["n"] for r in clock_window.prefix(**late)["rows"]], [0, 1])
        self.assertEqual(clock_window.prefix(**self.push(2516))["rows"], [])
        self.assertEqual(clock_window.prefix(**first), earlier)

    def test_arrival_must_cover_upstream_interval(self):
        # Midpoint 2450 ms fits. The upper endpoint is 125000 ns later.
        for delta, count in ((124999, 0), (125000, 1)):
            with self.subTest(delta=delta):
                if delta == 125000:
                    self.path = self.path.parent / "next"
                    self.head = inbox.create(self.path)["head"]
                    self.doc["receipts"] = []
                args = self.push(2480, (2450 * MS + delta, 1))
                self.assertEqual(len(clock_window.prefix(**args)["rows"]), count)

    def test_late_or_unknown_proof(self):
        args = self.push(2490, (2489 * MS, 5))
        for seen, count in ((None, 0), (2490 * MS + 1, 0), (2490 * MS, 1)):
            self.doc["receipts"][0]["known_ns"] = seen
            data = raw(self.doc)
            args.update(evidence=data, evidence_sha256=sha256(data).hexdigest())
            self.assertEqual(len(clock_window.prefix(**args)["rows"]), count)

    def test_wrong_receipt_clock_or_pin(self):
        args = self.push(2490, (2489 * MS, 5))
        other = self.push(2500)
        for change in (dict(receipt=other["receipt"]), dict(evidence_sha256="0" * 64),
                       dict(as_of_ns=2500 * MS), dict(epoch=1), dict(predictor="other")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                clock_window.prefix(**{**args, **change})
        self.assertEqual(inbox.status(self.path)["events"], 1)

    def test_missing_and_suspect(self):
        self.record["events"][5]["flags"] = ["suspect"]
        self.push(2490, (2489 * MS, 5), (2488 * MS, 3))
        no_proof = self.push(2500, (2499 * MS, 1))
        self.doc["receipts"].pop()
        data = raw(self.doc)
        no_proof.update(evidence=data, evidence_sha256=sha256(data).hexdigest())
        self.assertEqual(clock_window.prefix(**no_proof)["rows"], [])
