"""Synthetic local inbox contracts, including restart and independent checks."""
import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from kinet import archive, core, inbox, synthetic


def canonical(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


class InboxTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        work = root / ".work"
        self.assertTrue(work.resolve().is_relative_to(root))
        work.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=work)
        self.addCleanup(temp.cleanup)
        self.box = Path(temp.name) / "delivery"
        inbox.create(self.box)
        self.rec = synthetic.generate(seed=9, seconds=2, sequences=1)

    def batch(self, t, rows, prev=inbox.START):
        return dict(schema="kinet.inbox/1", run_id="run", seq="S001", predictor="m",
                    streams=self.rec["streams"], previous=prev, as_of_ns=t, deliveries=rows)

    def test_four_prefixes_and_legacy_recording(self):
        rec = self.rec
        gate = archive.DeliveryGate("run", "S001", "m", rec["streams"])
        rows = [[p["received_ns"] + p["n"] % 4 * 40_000_000, p] for p in rec["events"]]
        head = inbox.START
        history = []
        for cut in (500_000_000, 1_000_000_000, 1_500_000_000, 3_000_000_000):
            batch = self.batch(cut, [r for r in rows if r[0] <= cut] + [[None, None]], head)
            expected = gate.advance(cut, batch["deliveries"])
            ack = inbox.commit(self.box, batch)
            out = hashlib.sha256(canonical(expected)).hexdigest()
            head = hashlib.sha256(canonical(batch) + b"\n" + out.encode()).hexdigest()
            self.assertEqual(ack["receipt"], head)
            self.assertEqual(ack["output_sha256"], out)
            self.assertEqual(inbox.read(self.box, head), {"rows": expected, "receipt": ack})
            self.assertTrue(all(p["predictor_visible_ns"] <= cut for p in expected))
            history.append((batch, ack))
        self.assertEqual(inbox.status(self.box)["events"], len(rows))
        for batch, ack in reversed(history):
            self.assertEqual(inbox.commit(self.box, batch), ack)
        self.assertEqual(inbox.status(self.box)["batches"], 4)

    def test_failing_batch_cannot_advance(self):
        packet = self.rec["events"][0]
        first = self.batch(100_000_000, [[None, None]])
        ack = inbox.commit(self.box, first)
        self.assertEqual(ack["events"], 0)
        valid = self.batch(core.NS, [[core.NS, packet]], ack["receipt"])
        changed = copy.deepcopy(valid)
        changed["streams"]["imu"]["drift_ppm"] += 1
        for broken in (dict(valid, previous=inbox.START), changed, dict(valid, seq="other"),
                       dict(valid, predictor="other"), dict(valid, run_id="other"),
                       dict(valid, schema="kinet.inbox/2"), dict(valid, as_of_ns=True),
                       dict(valid, deliveries=[[None, packet]]),
                       dict(valid, deliveries=[[core.NS, packet], [core.NS+1, packet]]),
                       dict(valid, deliveries=[[90_000_000, packet]])):
            with self.assertRaises(ValueError):
                inbox.commit(self.box, broken)
            self.assertEqual(inbox.status(self.box)["head"], ack["receipt"])
        self.assertEqual(inbox.commit(self.box, valid)["events"], 1)

    def test_future_damage_does_not_change_a_verified_prefix(self):
        first = inbox.commit(self.box, self.batch(core.NS, [[core.NS, self.rec["events"][0]]]))
        second = inbox.commit(self.box, self.batch(2*core.NS, [], first["receipt"]))
        with sqlite3.connect(self.box/inbox.FILE) as db:
            db.execute("UPDATE batches SET request=? WHERE pos=2", (b"{}",))
        db.close()
        self.assertEqual(inbox.read(self.box, first["receipt"])["receipt"], first)
        with self.assertRaises(ValueError):
            inbox.read(self.box, second["receipt"])
        with self.assertRaises(ValueError):
            inbox.status(self.box)
        with self.assertRaises(ValueError):
            inbox.commit(self.box, self.batch(3*core.NS, [], second["receipt"]))

    def test_pinned_head_detects_clean_tail_removal(self):
        first = inbox.commit(self.box, self.batch(0, []))
        last = inbox.commit(self.box, self.batch(1, [], first["receipt"]))
        self.assertEqual(inbox.status(self.box, expected_head=last["receipt"])["batches"], 2)
        with sqlite3.connect(self.box / inbox.FILE) as db:
            db.execute("DELETE FROM batches WHERE pos=2")
        db.close()
        self.assertEqual(inbox.status(self.box)["head"], first["receipt"])
        with self.assertRaisesRegex(ValueError, "saved receipt"):
            inbox.status(self.box, expected_head=last["receipt"])
        with self.assertRaises(ValueError):
            inbox.read(self.box, last["receipt"])

    def test_no_overwrite_or_implicit_create(self):
        with self.assertRaises(FileExistsError):
            inbox.create(self.box)
        missing = self.box.parent/"missing"
        with self.assertRaises(ValueError):
            inbox.commit(missing, self.batch(1, []))
        self.assertFalse(missing.exists())
        with self.assertRaises(ValueError):
            inbox.read(self.box, "f"*64)
