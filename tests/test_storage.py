"""Verified local copies, with a private synthetic source for every test."""
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from kinet import archive, server, storage, synthetic
from kinet import archive_store as store


class StorageTests(unittest.TestCase):
    def setUp(self):
        folder = Path(__file__).resolve().parents[1] / ".work"
        folder.mkdir(exist_ok=True)
        scratch = tempfile.TemporaryDirectory(dir=folder)
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.src = self.root / "source"
        self.dst = self.root / "副本 two"
        self.rec = synthetic.generate(sequences=1, seconds=.5)
        archive.create(self.src, [("trial", self.rec)], block_events=16)
        self.original = {p.name: p.read_bytes() for p in self.src.iterdir()}
        self.plan = storage.preview(self.src, self.dst)

    def copy(self, cancel=None):
        storage.copy_verified(self.src, self.dst, self.plan["hashes"], cancel)

    def intact(self):
        self.assertFalse(self.dst.exists())
        self.assertEqual({p.name: p.read_bytes() for p in self.src.iterdir()}, self.original)
        self.assertEqual(list(self.root.iterdir()), [self.src])

    def test_read_only_default_then_copy_and_stale_index(self):
        self.assertEqual(storage.preview(self.src)["state"], "noTarget")
        self.intact()
        (self.src / "extra.txt").write_bytes(b"private")
        self.copy()
        self.assertEqual({p.name: p.read_bytes() for p in self.dst.iterdir()}, self.original)
        self.assertEqual(storage.preview(self.src, self.dst)["state"], "copyVerified")
        (self.dst / store.INDEX).write_bytes(b"broken")
        self.assertEqual(storage.preview(self.src, self.dst)["state"], "copyConflict")
        self.assertEqual(archive.inspect(self.src, deep=True)["index"], "verified")
        with self.assertRaises(ValueError):
            self.copy()
        self.assertEqual((self.dst / store.INDEX).read_bytes(), b"broken")

    def test_insufficient_capacity_and_disk_failure(self):
        with patch.object(storage.shutil, "disk_usage") as disk:
            disk.return_value.free = 1
            self.assertEqual(storage.preview(self.src, self.dst)["state"], "noSpace")
            with self.assertRaises(ValueError):
                self.copy()
        with patch.object(store, "sync", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.copy()
        self.intact()

    def test_cancel_during_io(self):
        signal = threading.Event()
        with patch.object(store, "sync", side_effect=lambda file: signal.set()):
            with self.assertRaises(InterruptedError):
                self.copy(signal)
        self.intact()

    def test_changed_after_preview(self):
        (self.src / store.DATA).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.copy()
        self.assertFalse(self.dst.exists())
        self.assertEqual(storage.preview(self.src, self.dst)["state"], "invalidSource")

    def test_exclusive_link_fallback_cleanup(self):
        link = os.link
        def fail(src, dst, **kwargs):
            if dst.name == store.LOG:
                raise OSError("interrupted")
            return link(src, dst, **kwargs)
        with patch.object(storage, "_publish", storage._link_publish):
            with patch.object(storage.os, "link", fail):
                with self.assertRaises(OSError):
                    self.copy()
            self.intact()
            self.copy()
        self.assertEqual(storage.preview(self.src, self.dst)["state"], "copyVerified")

    def test_racing_destination_preserved(self):
        publish = storage._publish
        def race(stage, dst, hashes, cancel):
            dst.mkdir()
            (dst / "existing").write_bytes(b"keep")
            publish(stage, dst, hashes, cancel)
        with patch.object(storage, "_publish", race), self.assertRaises(OSError):
            self.copy()
        self.assertEqual((self.dst / "existing").read_bytes(), b"keep")
        self.assertEqual(list(self.dst.iterdir()), [self.dst / "existing"])

    def test_untrusted_paths_and_imported_data(self):
        for target in (self.src, self.src / "nested", self.root / ".." / "escape"):
            with self.assertRaises(ValueError):
                storage.preview(self.src, target)
        other = self.root / "imported"
        archive.create(other, [("trial", dict(self.rec, source="import"))])
        self.assertEqual(storage.preview(other, self.dst)["state"], "syntheticOnly")
        self.assertFalse(self.dst.exists())

    def test_session_rejects_paths_and_invalid_tickets(self):
        session = server.Session(self.rec, archive_path=self.src, run_id="trial", copy_to=self.dst)
        def request(**body):
            return session.request("storage", dict(generation=0, **body))
        with self.assertRaises(ValueError):
            request(command="preview", target="other")
        ticket = request(command="preview")["ticket"]
        request(command="preview")
        with self.assertRaises(ValueError):
            request(command="copy", ticket=ticket)
        self.intact()
