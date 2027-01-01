"""Focused regression tests for read-only Kinet/1 migration checks."""
import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from kinet import cli, core


def telemetry(*ticks):
    return {
        "source": "synthetic", "schema": "kinet.recording/1",
        "streams": {"telemetry": {"device": "sample", "clock": "bench",
                     "origin_ns": 0, "drift_ppm": 0, "frame": "base_link",
                     "units": {"battery": "%"}}},
        "events": [{"seq": f"B{i}", "n": 0, "source_ns": t, "received_ns": t + 2,
                    "stream": "telemetry", "flags": [], "values": {"battery": 81}}
                   for i, t in enumerate(ticks)],
    }


class History(unittest.TestCase):
    def setUp(self):
        parent = Path(__file__).resolve().parents[1] / ".work"
        parent.mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=parent, prefix="historical sample ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def call(self, *args, code=0):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            status = cli.main([str(x) for x in args])
        self.assertEqual(status, code, stderr.getvalue())
        if code:
            self.assertEqual(stdout.getvalue(), "")
            self.assertTrue(stderr.getvalue())
            return stderr.getvalue()
        self.assertEqual(stderr.getvalue(), "")
        return stdout.getvalue()

    def test_eight_sparse_domains_without_grid_allocation(self):
        for offset in (-1, 0):
            path = self.root / f"{offset}.json"
            raw = telemetry(*([499_950_000_000] * 7), 500_000_000_000 + offset)
            path.write_text(json.dumps(raw), encoding="utf-8")
            check = json.loads(self.call("inspect", path, "--preflight"))
            self.assertEqual(check["alignment"], dict(hz=20, frames=80_001 + offset,
                                                      within_limit=(offset == -1), limit=80_000))
            self.assertEqual(check["events"], 8)
            self.assertEqual(check["schema"], "kinet.preflight/1")
        self.assertIn("--preflight", self.call("inspect", path, code=2))

    def test_half_nanosecond_and_unknown_visibility(self):
        raw = telemetry(312)
        # 312 / (1 - 1600 ppm) = 312.5 ns, rounded up. Reception follows at 314.
        raw["streams"]["telemetry"].update(origin_ns=2**53 - 1 - 312, drift_ppm=-1600)
        raw["events"][0]["source_ns"] = 2**53 - 1
        path = self.root / "台面.json"
        data = json.dumps(raw, indent=2).encode()
        path.write_bytes(data)
        sha = hashlib.sha256(data).hexdigest()
        row = json.loads(self.call("replay", path, "--speed", 0, "--history", "kinet.history/1",
                                   sha, "--start-ns", 313, "--end-ns", 313))
        self.assertEqual(row["event"]["t_ns"], 313)
        self.assertEqual(row["event"]["received_ns"], 314)
        self.assertEqual(row["timeline"], "capture")
        self.assertIsNone(row["predictor_visible_ns"])
        self.assertIsNone(row["predictor_delivery_ns"])
        self.assertEqual(row["file_sha256"], sha)
        self.assertEqual(path.read_bytes(), data)

    def test_csv_transport_bytes_and_late_invalid_row(self):
        path = self.root / "old.csv"
        text = core.dumps(telemetry(50, 60), "csv")
        data = text.replace("\n", "\r\n").encode("utf-8-sig")
        path.write_bytes(data)
        info = json.loads(self.call("inspect", path, "--preflight"))
        self.assertEqual(info["file_sha256"], hashlib.sha256(data).hexdigest())
        self.assertNotEqual(info["source_id"], info["file_sha256"])
        args = ["replay", path, "--speed", 0, "--limit", 1, "--history", info["history_schema"]]
        self.assertIn("mismatch", self.call(*args, info["source_id"], code=2))
        row = json.loads(self.call(*args, info["file_sha256"]))
        self.assertEqual(row["source_id"], info["source_id"])
        self.assertEqual(row["event"]["seq"], "B0")
        bad = data.replace(b",60,62,", b",60,,")
        self.assertNotEqual(data, bad)
        incomplete = self.root / "missing.csv"
        incomplete.write_bytes(bad)
        args[1] = incomplete
        self.assertIn("CSV row 3", self.call(*args, hashlib.sha256(bad).hexdigest(), code=2))
        self.assertEqual(incomplete.read_bytes(), bad)
        self.assertEqual(path.read_bytes(), data)

    def test_fractional_grid_cutoffs_in_existing_align(self):
        for hz in (3, 7, 20, 73, 999):
            boundary = 2_000_000_000 // hz
            for end in (boundary - 1, boundary):
                grid = core.align(telemetry(end), hz=hz)
                expected = [i * 1_000_000_000 // hz for i in range(3)
                            if i * 1_000_000_000 // hz <= end]
                self.assertEqual([x["t_ns"] for x in grid], expected)
