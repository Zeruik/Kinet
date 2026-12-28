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

    def test_lost_reply_and_external_anchor(self):
        path = self.box / inbox.FILE
        original = path.read_bytes()
        request = self.batch(1, [[None, None]])
        check = inbox.reconcile(self.box, request)
        self.assertEqual(check, dict(schema="kinet.inbox-check/1", status="absent",
                                     head=inbox.START, receipt=None))
        self.assertEqual(path.read_bytes(), original)
        with self.assertRaises(ValueError):
            inbox.reconcile(self.box, dict(request, deliveries=[[2, self.rec["events"][0]]]))
        first = inbox.commit(self.box, request)
        second = inbox.commit(self.box, self.batch(2, [], first["receipt"]))
        before = path.read_bytes()
        result = inbox.reconcile(self.box, request, anchor=second["receipt"])
        self.assertEqual(result["status"], "committed")
        self.assertEqual(result["receipt"], first)
        self.assertEqual(result["head"], second["receipt"])
        other = inbox.reconcile(self.box, dict(request, deliveries=[]))
        self.assertEqual((other["status"], other["receipt"]), ("conflict", None))
        with self.assertRaisesRegex(ValueError, "predecessor absent"):
            inbox.reconcile(self.box, self.batch(3, [], "f"*64))
        self.assertEqual(path.read_bytes(), before)
        db = sqlite3.connect(path)
        with db:
            db.execute("UPDATE batches SET request=? WHERE pos=2", (b"{}",))
        with self.assertRaises(ValueError):
            inbox.reconcile(self.box, request)
        with db:
            db.execute("DELETE FROM batches WHERE pos=2")
        db.close()
        with self.assertRaisesRegex(ValueError, "anchor absent"):
            inbox.reconcile(self.box, request, anchor=second["receipt"])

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

    def test_stream_interleaved_writer_and_retries(self):
        first = self.batch(1, [])
        other = []
        def feed():
            yield first
            second = self.batch(2, [], inbox.status(self.box)["head"])
            other.append(inbox.commit(self.box, second))
            yield second
            yield first
            yield self.batch(3, [], other[0]["receipt"])
        stream = inbox.commit_stream(self.box, feed())
        one = next(stream)
        original = one.copy()
        one["receipt"] = "mutated"
        self.assertEqual(next(stream), other[0])
        self.assertEqual(next(stream), original)
        self.assertEqual(next(stream)["index"], 3)
        stream.close()
        self.assertEqual(inbox.status(self.box)["batches"], 3)

    def test_stream_does_not_skip_payload_or_tail_verification(self):
        for mutation in ("DELETE FROM batches", "UPDATE batches SET request=x'7b7d'",
                         "UPDATE batches SET digest='fake'"):
            with self.subTest(mutation=mutation):
                folder = self.box.parent / ("case" + str(len(list(self.box.parent.iterdir()))))
                inbox.create(folder)
                def feed():
                    yield self.batch(1, [])
                    yield self.batch(2, [], ack["receipt"])
                stream = inbox.commit_stream(folder, feed())
                ack = next(stream)
                with sqlite3.connect(folder / inbox.FILE) as db:
                    db.execute(mutation)
                db.close()
                with self.assertRaises(ValueError):
                    next(stream)
                self.assertEqual(list(stream), [])

    def test_cancel_after_insert_rolls_back_and_stops_iteration(self):
        from threading import Event
        from unittest.mock import patch
        cancel = Event()
        connect = sqlite3.connect

        class Interrupt(sqlite3.Connection):
            def execute(self, sql, *args):
                result = super().execute(sql, *args)
                if sql.startswith("INSERT"):
                    cancel.set()
                return result
        def stop(*a, **kw):
            return connect(*a, factory=Interrupt, **kw)
        request = self.batch(10, [])
        with patch.object(sqlite3, "connect", stop), self.assertRaises(inbox.CancelledError):
            inbox.commit(self.box, request, cancel=cancel)
        self.assertEqual(inbox.status(self.box)["head"], inbox.START)
        cancel.clear()
        def feed():
            yield request
            self.fail("input advanced after cancellation")
        stream = inbox.commit_stream(self.box, feed(), cancel=cancel)
        ack = next(stream)
        cancel.set()
        with self.assertRaises(inbox.CancelledError):
            next(stream)
        self.assertEqual(inbox.read(self.box, ack["receipt"])["receipt"], ack)

    def test_real_sqlite_limits_on_temporary_connection(self):
        from unittest.mock import patch
        connect = sqlite3.connect
        r = self.rec
        request = self.batch(3*core.NS, [[p["received_ns"], p] for p in r["events"]])
        for pragma, code in (("max_page_count=1", "full"), ("query_only=ON", "readonly")):
            def limited(*a, **kw):
                db = connect(*a, **kw)
                db.execute("PRAGMA " + pragma)
                return db
            with patch.object(sqlite3, "connect", limited), self.assertRaises(inbox.InboxError) as error:
                inbox.commit(self.box, request)
            self.assertEqual(error.exception.code, code)
            self.assertEqual(inbox.status(self.box)["batches"], 0)
        self.assertEqual(inbox.commit(self.box, request)["events"], len(r["events"]))

    def test_no_overwrite_or_implicit_create(self):
        with self.assertRaises(FileExistsError):
            inbox.create(self.box)
        missing = self.box.parent/"missing"
        with self.assertRaises(ValueError):
            inbox.commit(missing, self.batch(1, []))
        self.assertFalse(missing.exists())
        with self.assertRaises(ValueError):
            inbox.read(self.box, "f"*64)
