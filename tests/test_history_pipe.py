"""A closed consumer must not be counted as successful history delivery."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class HistoryPipe(unittest.TestCase):
    def test_closed_consumer(self):
        root = Path(__file__).resolve().parents[1]
        scratch = root / ".work"
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as tmp:
            path = Path(tmp) / "tiny.json"
            record = {
                "schema": "kinet.recording/1", "source": "synthetic",
                "streams": {"imu": dict(device="desk", clock="local", origin_ns=0,
                                        drift_ppm=0, frame="world_xy",
                                        units={"ax": "m/s^2", "ay": "m/s^2"})},
                "events": [dict(seq="A", stream="imu", n=0, source_ns=0, received_ns=7,
                                flags=[], values={"ax": 1, "ay": 2})],
            }
            raw = json.dumps(record).encode()
            path.write_bytes(raw)
            pin = hashlib.sha256(raw).hexdigest()
            for flags in ("-SB", "-SBu"):
                for args in (["inspect", path, "--preflight"],
                             ["replay", path, "--history", "kinet.history/1", pin, "--speed", "0"]):
                    with self.subTest(flags=flags, command=args[0]):
                        reader, writer = os.pipe()
                        os.close(reader)
                        with os.fdopen(writer, "wb") as sink:
                            result = subprocess.run(
                                [sys.executable, flags, "-m", "kinet", *args],
                                cwd=root, stdout=sink, stderr=subprocess.PIPE, timeout=15)
                        self.assertEqual(result.returncode, 3, result.stderr)
                        self.assertIn(b"discard", result.stderr)
                        self.assertNotIn(b"Exception ignored", result.stderr)
            self.assertEqual(path.read_bytes(), raw)
