"""Recovery from independent immutable archives, including damaged cache files."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from kinet import clock_window, inbox
from tools.roll_trial import segment, digest, raw, MS
from tools.recovery_trial import slots


class Recovery(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.entries, self.states = [], []
        state = pin = None
        for i in range(3):
            box = self.root / f"box-{i:04d}"
            batch, doc = segment(3000 + 40 * i, 40, pin)
            inbox.create(box)
            ack = inbox.commit(box, batch)
            doc["receipt"] = ack["receipt"]
            data = raw(doc)
            (self.root / f"proof-{i:04d}.json").write_bytes(data)
            _, state = clock_window.roll(box, doc["receipt"], data, evidence_sha256=digest(data),
                                         seq="first", predictor="pose", epoch=0, as_of_ns=ack["as_of_ns"],
                                         previous=state, previous_sha256=pin)
            pin = digest(state)
            self.entries.append(dict(receipt=doc["receipt"], proof_sha256=digest(data),
                                     as_of_ns=ack["as_of_ns"], checkpoint_sha256=pin))
            self.states.append(state)

    def rebuild(self, count=3, prior=None, **changes):
        data = raw(dict(schema="kinet.clock-catalog/1", seq="first", epoch=0,
                        predictor="pose", segments=self.entries[:count]))
        opts = dict(catalog_sha256=digest(data), as_of_ns=(3000 + 40 * count) * MS, resume=prior)
        return clock_window.recover(self.root, data, **dict(opts, **changes))[1]

    def test_read_only_inspection(self):
        data = raw(dict(schema="kinet.clock-catalog/1", seq="first", epoch=0,
                        predictor="pose", segments=self.entries))
        def inspect(candidate):
            return clock_window.inspect_history(self.root, data, catalog_sha256=digest(data),
                                                as_of_ns=3120 * MS, candidate=candidate)
        for item, role in zip([*self.states, None, b"bad"],
                              ["historical", "predecessor", "current", "not-supplied", "unrecognized"]):
            result = inspect(item)
            self.assertEqual(result["role"], role)
            self.assertEqual(result["can_resume"], role == "predecessor")
            self.assertEqual(result["checkpoint_sha256"], digest(self.states[-1]))
            self.assertNotIn("rows", result)
        (self.root / "proof-0000.json").write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "digest"):
            inspect(self.states[1])

    def test_stale_and_damaged_checkpoint(self):
        for bad in (self.states[0], self.states[1][:-1], self.states[2]):
            with self.assertRaisesRegex(ValueError, "Stale"):
                self.rebuild(prior=bad)
        self.assertEqual(self.rebuild(), self.states[2])
        self.assertEqual(self.rebuild(prior=self.states[1]), self.states[2])

    def test_no_later_cut_or_changed_catalog(self):
        with self.assertRaisesRegex(ValueError, "cutoff"):
            self.rebuild(as_of_ns=3080 * MS)
        with self.assertRaisesRegex(ValueError, "digest"):
            self.rebuild(catalog_sha256="0" * 64)
        self.entries[2]["checkpoint_sha256"] = "1" * 64
        with self.assertRaisesRegex(ValueError, "differs"):
            self.rebuild()

    def test_trust_scope_and_immutable_past(self):
        tail = self.root / "proof-0002.json"
        original = tail.read_bytes()
        tail.write_bytes(original[:-1])
        self.assertEqual(self.rebuild(count=2), self.states[1])
        with self.assertRaisesRegex(ValueError, "digest"):
            self.rebuild(prior=self.states[1])
        self.assertEqual(tail.read_bytes(), original[:-1])
        tail.write_bytes(original)
        (self.root / "proof-0000.json").write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "digest"):
            self.rebuild()
        # Fast suffix verification intentionally does not certify older source files.
        self.assertEqual(self.rebuild(prior=self.states[1]), self.states[2])

    def test_rotation_is_explicit_and_local(self):
        folder = self.root / "cache"
        with self.assertRaises(ValueError):
            slots(folder, keep=0)
        save = slots(folder, keep=2)
        old = save(0, self.states[0])
        last = save(1, self.states[1])
        old.write_bytes(b"unrecognized")
        with self.assertRaisesRegex(ValueError, "changed"):
            save(2, self.states[2])
        self.assertEqual(old.read_bytes(), b"unrecognized")
        self.assertEqual(last.read_bytes(), self.states[1])
        self.assertEqual(self.rebuild(), self.states[2])
