"""Adversarial state transitions and independent checks for annotation replay."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from kinet import core, dataset, journal, learning, runtime, server, synthetic
from kinet.workspace import Workspace, decode, encode

ROOT = Path(__file__).resolve().parents[1]


def label(text, n=0):
    return {"seq": "S001", "start_ns": n, "end_ns": n + 20, "text": text}


def change(ws, *rows):
    return ws.replace_labels({**ws.label_file(), "labels": list(rows)}, ws.revision)


def digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class History(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recording = synthetic.generate(19, 3, 1.5)

    def setUp(self):
        (ROOT / ".work").mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=ROOT / ".work", prefix="history ")
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "标注 音轨.jsonl"
        self.ws = Workspace(self.recording)

    def parse(self, raw, **kwargs):
        return journal.Journal.parse(self.ws.source_id, self.ws.by_seq, raw, **kwargs)

    def test_edit_chain_replays_against_independent_snapshot_oracle(self):
        ws = self.ws
        rng = random.Random(18)
        oracle, index = [[]], 0
        for i in range(120):
            action = rng.choice(["edit", "undo", "redo"])
            if action == "undo" and index:
                ws.journal.apply("undo", i)
                index -= 1
            elif action == "redo" and index < len(oracle) - 1:
                ws.journal.apply("redo", i)
                index += 1
            else:
                rows = list(oracle[index])
                if len(rows) >= 5 or rows and rng.choice([True, False]):
                    rows.pop(rng.randrange(len(rows)))
                rows.insert(rng.randint(0, len(rows)), label(f"区间 {i}", i))
                change(ws, *rows)
                oracle = oracle[:index + 1] + [rows]
                index += 1
            self.assertEqual(ws.labels, oracle[index])
            self.assertEqual(ws.revision, i + 1)
        raw = ws.export("journal").encode()
        fresh = self.parse(raw, expect_head=ws.journal.head)
        self.assertEqual(fresh.labels, oracle[index])
        self.assertEqual(fresh.summary(), ws.journal.summary())
        self.assertEqual(fresh.export().encode(), raw)
        previous = None
        for i, line in enumerate(raw.splitlines()):
            entry = json.loads(line)
            sha = entry.pop("sha256")
            self.assertEqual(sha, digest(entry))
            if i:
                self.assertEqual((entry["parent"], entry["revision"]), (previous, i))
            previous = sha
        self.assertEqual(ws.journal.head, previous)

    def test_torn_tail_and_modified_rows_preserve_only_valid_prefix(self):
        ws = self.ws
        change(ws, label("turn"))
        first = ws.export("journal").encode()
        trusted = ws.journal.head
        change(ws, label("reverse"))
        second = ws.export("journal").encode()
        change(ws, label("next"))
        raw = ws.export("journal").encode()
        for damaged in (second[:-7], raw.replace(b"reverse", b"forward"),
                        first + raw[len(second):], first + first, first + b"{\n"):
            with self.assertRaises(ValueError):
                self.parse(damaged)
            recovered = self.parse(damaged, prefix=True)
            self.assertEqual(recovered.export().encode(), first)
            self.assertEqual(recovered.labels, [label("turn")])
            self.assertEqual(recovered.head, trusted)
        # A complete older prefix needs an external expected head to detect rollback.
        with self.assertRaises(ValueError):
            self.parse(first, expect_head=ws.journal.head)
        with self.assertRaises(ValueError):
            self.parse(raw.replace(ws.source_id.encode(), b"1" * 64), prefix=True)
        # A rehashed but semantically invalid undo cannot enter the state machine.
        wrong = {"parent": trusted, "revision": 2, "action": "undo", "target": 99}
        with self.assertRaises(ValueError):
            self.parse(first + encode({**wrong, "sha256": digest(wrong)}).encode())

    def test_conflicting_edits_and_failed_flush_never_commit_memory(self):
        ws = self.ws
        ws.bind_journal(self.file, create=True)
        other = Workspace(self.recording)
        other.bind_journal(self.file)
        change(ws, label("A"))
        expected = self.file.read_bytes()
        with self.assertRaises(ValueError):
            change(other, label("B"))
        self.assertEqual(other.revision, 0)
        self.assertEqual(self.file.read_bytes(), expected)
        with self.assertRaises(FileExistsError):
            Workspace(self.recording).bind_journal(self.file, create=True)
        with patch("kinet.journal.os.fsync", side_effect=OSError("flush failed")):
            with self.assertRaises(OSError):
                change(ws, label("unconfirmed"))
        self.assertEqual(ws.revision, 1)
        self.assertEqual(ws.labels, [label("A")])
        # fsync may fail after the record reached the file. Require inspection.
        with self.assertRaises(ValueError):
            change(ws, label("retry"))
        reopened = Workspace(self.recording)
        reopened.bind_journal(self.file)
        self.assertEqual(reopened.labels, [label("unconfirmed")])
        self.assertEqual(reopened.revision, 2)
        reopened.journal.apply("undo", 2)
        self.assertEqual(reopened.labels, [label("A")])

    def test_undo_branch_restart_copies_and_locked_state(self):
        ws = self.ws
        ws.bind_journal(self.file, create=True)
        custom = label("first")
        change(ws, custom)
        custom["text"] = "outside"
        ws.labels[0]["text"] = "outside"
        self.assertEqual(ws.labels, [label("first")])
        change(ws, label("second"))
        ws.journal.apply("undo", 2)
        change(ws, label("third"))
        self.assertFalse(ws.journal.summary()["can_redo"])
        with self.assertRaises(ValueError):
            ws.journal.apply("redo", 4)
        with self.assertRaises(ValueError):
            ws.journal.apply("undo", 3)
        session = server.Session(self.recording, journal=self.file)
        self.assertEqual(session.summary()["labels"], [label("third")])
        self.assertEqual(session.summary()["revision"], 4)
        with self.assertRaises(ValueError):
            session.request("generate", {"generation": 0, "revision": 4})
        result = session.request("undo", {"generation": 0, "revision": 4})
        self.assertEqual(result["labels"], [label("first")])
        self.assertEqual(result["revision"], 5)
        with self.assertRaises(ValueError):
            session.request("export", {"generation": 0, "revision": 4, "item": "journal"})
        self.assertTrue(self.file.read_bytes().startswith(ws.export("journal").encode()))

    def test_real_process_exit_and_new_process_resume(self):
        recording = self.file.with_suffix(".json")
        recording.write_text(core.dumps(self.recording), encoding="utf-8")
        code = """import os, sys
from pathlib import Path
from kinet.cli import load
from kinet.workspace import Workspace
w = Workspace(load(Path(sys.argv[1])))
w.bind_journal(Path(sys.argv[2]), create=True)
w.replace_labels({**w.label_file(), "labels": [dict(seq="S001", start_ns=0, end_ns=20, text="kept")]},0)
os._exit(42)
"""
        result = subprocess.run([sys.executable, "-B", "-c", code, recording, self.file],
                                cwd=ROOT, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 42, result.stderr[:200])
        self.ws.bind_journal(self.file)
        self.assertEqual(self.ws.labels, [label("kept")])
        self.assertEqual(self.ws.revision, 1)
        copy = self.file.with_suffix(".copy")
        if hasattr(os, "link"):
            try:
                os.link(self.file, copy)
            except OSError:
                return
            with self.assertRaises(ValueError):
                change(self.ws, label("unexpected"))

    def test_snapshot_remains_separate_and_recovery_is_explicit(self):
        ws = self.ws
        change(ws, label("deleted"))
        change(ws, label("visible"))
        self.assertNotIn("deleted", ws.export("labels"))
        self.assertIn("deleted", ws.export("journal"))
        self.assertNotIn("deleted", encode(ws.journal.history()))
        restored = Workspace(self.recording)
        with self.assertRaises(ValueError):
            restored.restore_journal(ws.export("journal")[:-2], 0)
        self.assertEqual(restored.revision, 0)
        restored.restore_journal(ws.export("journal"), 0)
        self.assertEqual(restored.labels, ws.labels)
        with self.assertRaises(ValueError):
            restored.restore_journal(ws.export("journal"), 0)
        restored.journal.apply("undo", 2)
        self.assertEqual(restored.labels, [label("deleted")])

class SubjectIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recording = synthetic.generate(42, 8, 2)

    def setUp(self):
        self.ws = Workspace(self.recording)
        self.manifest = self.ws.group_file()
        self.manifest["subjects"] = {f"S{i+1:03}": f"G{i//2+1}" for i in range(8)}

    def test_subject_bound_holdout_uses_no_label_or_subject_features(self):
        ws = self.ws
        ws.assign_groups(self.manifest)
        subjects = self.manifest["subjects"]
        train, test = (set(subjects[s] for s in ws.data["split"][part])
                       for part in ("train", "test"))
        self.assertFalse(train & test)
        self.assertEqual(train | test, set(subjects.values()))
        self.assertEqual(len(ws.data["split"]["test"]), 2)
        original = ws.training["model"]
        change(ws, label("Private annotation"))
        pinned = ws.derived_data(pin_journal=True)
        dataset.validate(pinned)
        self.assertEqual(pinned["journal_head"], ws.journal.head)
        self.assertNotIn("Private annotation", encode(pinned))
        self.assertEqual(learning.fit(pinned), original)
        self.assertEqual(ws.training["model"], original)
        self.assertNotIn("subjects", original)
        # A held-out visual signal may change. Training must remain identical.
        held = ws.data["split"]["test"][0]
        frames = decode(encode(ws.frames))
        for frame in frames:
            if frame["seq"] == held and frame["values"]["cx"] is not None:
                frame["values"]["cx"] += 1.75
        modified = dataset.build(frames, "a" * 64, subjects=subjects)
        self.assertEqual(learning.fit(modified), original)

    def test_mismatched_or_crossed_groups_rejected_even_after_rehash(self):
        ws = self.ws
        ws.assign_groups(self.manifest)
        original = ws.training["model"]
        for invalid in ({"S001": "one"}, {s: "only" for s in ws.by_seq},
                        {**self.manifest["subjects"], "S001": False}):
            with self.assertRaises(ValueError):
                ws.assign_groups({**self.manifest, "subjects": invalid})
            self.assertEqual(ws.training["model"], original)
        with self.assertRaises(ValueError):
            ws.assign_groups({**self.manifest, "source_id": "b" * 64})
        forged = decode(encode(ws.data))
        forged["split"]["train"].append(forged["split"]["test"].pop())
        forged["sha256"] = dataset._digest({k: v for k, v in forged.items() if k != "sha256"})
        with self.assertRaisesRegex(ValueError, "split"):
            dataset.validate(forged)
        ws.assign_groups(None)
        self.assertFalse(ws.summary()["trained"])
        self.assertEqual(ws.data["schema"], "kinet.dataset/1")

    def test_group_change_invalidates_other_sessions_and_old_predictions(self):
        session = server.Session(self.recording)
        session.request("train", {"generation": 0})
        change(session.ws, label("preserved"))
        reply = session.request("groups", {"generation": 0, "revision": 1,
                                            "raw": encode(self.manifest)})
        self.assertEqual(reply["labels"], [label("preserved")])
        self.assertEqual(reply["generation"], 1)
        self.assertTrue(reply["grouped"])
        self.assertFalse(reply["trained"])
        for op in ("train", "undo", "groups", "infer"):
            with self.assertRaises(ValueError):
                session.request(op, {"generation": 0, "revision": 1})

    def test_old_producer_artifacts_are_compatible_but_unknown_versions_fail(self):
        ws = self.ws
        predictor = ws.training["model"]
        y = next(dataset.windows(ws.data, "test"))[0]
        for version in ("0.2.0", "0.2.1", "0.2.2", "0.2.3", "0.3.0", "0.4.0", "0.5.0", "0.6.0", "0.7.0"):
            with self.subTest(version=version):
                historical = dataset.with_producer_for_replay(ws.data, version)
                model = dataset.with_producer_for_replay(predictor, version)
                self.assertEqual(learning.evaluate(model, historical)["rmse_m"],
                                 ws.training["metrics"]["rmse_m"])
        old_model = dataset.with_producer_for_replay(predictor, "0.1.0")
        old_data = dataset.with_producer_for_replay(ws.data, "0.1.0")
        old_bundle = dataset.with_producer_for_replay(runtime.convert(old_model), "0.1.0")
        self.assertEqual(learning.evaluate(old_model, old_data)["rmse_m"],
                         ws.training["metrics"]["rmse_m"])
        self.assertEqual(runtime.predict(old_bundle, y), runtime.predict(ws.training["bundle"], y))
        with self.assertRaises(ValueError):
            dataset.with_producer_for_replay(predictor, "unknown")
