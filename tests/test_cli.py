"""Terminal subprocess tests in a disposable, project-local directory."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from kinet import __version__

ROOT = Path(__file__).resolve().parents[1]


class Terminal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parent = ROOT / ".work"
        parent.mkdir(exist_ok=True)
        folder = tempfile.TemporaryDirectory(dir=parent, prefix="cli test ")
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)
        cls.record = cls.folder / "录制.json"
        cls.exec_cli("record", "--seed", "19", "--sequences", "3", "--seconds", "1",
                     "-o", cls.record)

    @classmethod
    def exec_cli(cls, *args, code=0):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-m", "kinet", *args],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
            env={**os.environ, "PYTHONNOUSERSITE": "1"}, timeout=120,
        )
        if result.returncode != code:
            raise AssertionError((args[0], result.returncode, result.stderr[:300]))
        if code:
            if not result.stderr or "Traceback" in result.stderr:
                raise AssertionError("Expected a controlled diagnostic")
            return result.stderr
        return result.stdout

    def test_replay_filters_and_exact_time_anchors(self):
        lines = self.exec_cli("replay", self.record, "--speed", "0", "--seq", "S002",
                              "--stream", "encoder", "--limit", "3", "--start-ns",
                              "50000000", "--end-ns", "100000000")
        events = [json.loads(s) for s in lines.splitlines()]
        self.assertEqual(len(events), 3)
        self.assertEqual((events[0]["t_ns"], events[-1]["t_ns"]), (50_000_000, 100_000_000))
        self.assertTrue(all((r["seq"], r["stream"]) == ("S002", "encoder") for r in events))
        self.exec_cli("replay", self.record, "--speed", "nan", code=2)
        self.exec_cli("replay", self.record, "--seq", "S099", code=2)

    def test_label_search_and_no_overwrite(self):
        labels = self.folder / "labels.json"
        cmd = ("label", self.record, "--text", "Turn · 转向", "--seq", "S001",
               "--start-ns", "50000000", "--end-ns", "100000000", "-o", labels)
        self.exec_cli(*cmd)
        original = labels.read_bytes()
        self.exec_cli(*cmd, code=2)
        self.assertEqual(labels.read_bytes(), original)
        hits = self.exec_cli("search", self.record, "--labels", labels, "--text", "TURN")
        self.assertEqual([json.loads(s)["t_ns"] for s in hits.splitlines()], [50_000_000, 100_000_000])
        bad = self.folder / "bad.json"
        bad.write_text('{"schema":', encoding="utf-8")
        self.exec_cli("record", "--input", bad, "-o", labels, code=2)
        self.assertEqual(labels.read_bytes(), original)

    def test_demo_verify_checksum_and_recomputed_semantics(self):
        root = self.folder / "demo"
        result = json.loads(self.exec_cli("demo", "--seconds", "1", "--sequences", "3", "-o", root))
        self.assertEqual((result["verified"], result["version"]), (9, __version__))
        self.assertEqual(result, json.loads(self.exec_cli("verify", root)))
        self.exec_cli("demo", "-o", root, code=2)
        target = root / "prediction.json"
        data = json.loads(target.read_bytes())
        data["delta_m"][0] += .25
        target.write_bytes(json.dumps(data).encode())
        self.assertIn("checksum", self.exec_cli("verify", root, code=2))
        manifest = root / "SHA256SUMS"
        lines = manifest.read_text("ascii").splitlines()
        lines[-1] = hashlib.sha256(target.read_bytes()).hexdigest() + "  prediction.json"
        manifest.write_bytes(("\n".join(lines) + "\n").encode())
        self.assertIn("inference", self.exec_cli("verify", root, code=2))

    def test_cli_rejects_incomplete_training_without_creating_outputs(self):
        output = self.folder / "short"
        self.exec_cli("demo", "--sequences", "1", "--seconds", "1", "-o", output, code=2)
        self.assertFalse(output.exists())
        self.exec_cli("demo", "--sequences", "2", "--seconds", "1", "-o", output)
        self.assertTrue((output / "SHA256SUMS").is_file())
