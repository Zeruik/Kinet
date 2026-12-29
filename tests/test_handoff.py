"""Independent batch oracle and adversarial examples for the two-table lesson."""

import csv
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest

from examples import handoff as h

READER = os.environ.get("KINET_HANDOFF_READER")
if READER:
    if hashlib.sha256(Path(READER).read_bytes()).hexdigest() != h.READER:
        raise RuntimeError("Reader digest mismatch")
    sys.path.insert(0, str(Path(READER).resolve()))
from kinet.archive import DeliveryGate


def rows(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8"))))


def variant(tables):
    # Test only. Author a new synthetic fixture while keeping the original receipts.
    return h.checked(tables, tuple(hashlib.sha256(data).hexdigest() for data in tables))


def oracle(tables, age):
    """Exhaustively scan the two original tables without the streaming gate."""
    main, vision = map(rows, tables)

    def key(row):
        return ".".join(row[field] for field in ("subject", "session", "segment"))

    def usable(row, now):
        return row["visible_ms"] != "" and int(row["visible_ms"]) <= now

    for row in main:
        tick = int(row["timestamp_ms"])
        if not usable(row, tick):
            continue
        candidates = [v for v in vision if key(v) == key(row) and usable(v, tick)
                      and 0 <= tick - int(v["timestamp_ms"]) <= age]
        hit = None
        if candidates:
            v = max(candidates, key=lambda x: int(x["timestamp_ms"]))
            hit = dict(n=int(v["n"]), capture_ms=int(v["timestamp_ms"]),
                       visible_ms=int(v["visible_ms"]), cx=float(v["cx_m"]), cy=float(v["cy_m"]))
        yield dict(seq=key(row), decision_ms=tick, vision=hit,
                   main=dict(ax=float(row["imu_ax_m_s2"]), ay=float(row["imu_ay_m_s2"]),
                             motor_deg=float(row["motor_deg"])))


class Handoff(unittest.TestCase):
    def setUp(self):
        self.tables = h.inputs()
        self.main, self.vision = self.tables
        self.out = list(h.replay(h.checked(self.tables), DeliveryGate))

    def test_offline_counterexample_and_delivery(self):
        v = rows(self.vision)[0]
        self.assertLessEqual(int(v["timestamp_ms"]), 140)
        self.assertLessEqual(int(v["received_ms"]), 140)
        self.assertEqual(int(v["ready_ms"]), 160)
        self.assertEqual([r["decision_ms"] for r in self.out[:3]], [140, 160, 180])
        self.assertIsNone(self.out[0]["vision"])
        self.assertEqual(self.out[1]["vision"], self.out[2]["vision"])
        self.assertEqual(self.out[2]["vision"]["capture_ms"], 100)
        # P2 has the same completion time but the predictor only sees it at 190.
        self.assertIsNone(self.out[-2]["vision"])
        self.assertEqual(self.out[-1]["vision"]["visible_ms"], 190)

    def test_reorder_expiry_and_isolation(self):
        self.assertEqual(len(self.out), 11)
        self.assertEqual([r["vision"]["n"] for r in self.out[3:6]], [3, 3, 3])
        self.assertEqual([r["vision"] for r in self.out[6:9]], [None] * 3)
        self.assertEqual({r["seq"] for r in self.out[7:9]}, {"P1.S1.B", "P1.S2.A"})
        keys = h.checked(self.tables)
        self.assertEqual((len(keys), len({k[0] for k in keys})), (5, 3))
        self.assertFalse(any(r["seq"].startswith("P3.") for r in self.out))

    def test_future_unknown_and_target_noninterference(self):
        def result(a, b):
            return list(h.replay(variant((a, b)), DeliveryGate))

        changed = result(self.main, self.vision.replace(b"1.1,0.3", b"8.1,0.3"))
        self.assertEqual(h.encode(changed[:1]), h.encode(self.out[:1]))
        self.assertNotEqual(h.encode(changed[1:3]), h.encode(self.out[1:3]))
        future = result(self.main, self.vision.replace(b"1.3,0.5", b"8.3,0.5"))
        self.assertEqual(h.encode(future[:3]), h.encode(self.out[:3]))
        self.assertNotEqual(future[3], self.out[3])
        hidden = result(self.main.replace(b",20,0.2,0.1,21", b",20,0.2,0.1,99")
                        .replace(b",,15,0.3", b",,95,0.3"),
                        self.vision.replace(b"9.9,9.8", b"3.4,3.5"))
        self.assertEqual(h.encode(hidden), h.encode(self.out))

    def test_incorrect_evidence_and_resets_rejected(self):
        with self.assertRaisesRegex(ValueError, "fixture bytes"):
            h.checked((self.main, self.vision[:-1]))
        for old, new, reason in (
            (b"145,,", b"145,145,", "log mismatch"),
            (b"160,190,", b"160,160,", "log mismatch"),
            (b"120,160,160", b"120,161,160", "Inconsistent"),
            (b"ms,130,", b"ms,90,", "clock resets"),
            (b"A,1,trial", b"A,0,trial", "Duplicate"),
            (b"trial,ms", b"trial,us", "clock"),
        ):
            with self.subTest(new=new), self.assertRaisesRegex(ValueError, reason):
                variant((self.main, self.vision.replace(old, new, 1)))

    def test_batch_oracle_and_row_order(self):
        lines = self.vision.splitlines()
        reverse = b"\n".join([lines[0], *lines[:0:-1]]) + b"\n"
        for age in (0, 59, 60, 79, 80, 240, 241):
            actual = list(h.replay(variant((self.main, reverse)), DeliveryGate, age))
            self.assertEqual(actual, list(oracle(self.tables, age)))

    @unittest.skipUnless(READER, "Set KINET_HANDOFF_READER to the public 0.5.0 pyz")
    def test_public_reader_cli(self):
        cmd = [sys.executable, "-I", "-S", "-B", str(h.HERE / "handoff.py"), READER]
        for age in (79, 240):
            actual = subprocess.check_output(cmd + ["--age-ms", str(age)], timeout=15)
            self.assertEqual(actual, h.encode(oracle(self.tables, age)))
            print(f"age={age} ms, rows={len(actual.splitlines())}, sha256={hashlib.sha256(actual).hexdigest()}")
        bad = subprocess.run(cmd + ["--age-ms", "-1"], capture_output=True, timeout=15)
        self.assertEqual((bad.returncode, bad.stdout), (2, b""))
        self.assertIn(b"nonnegative", bad.stderr)
        self.assertEqual(self.tables, h.inputs())
