"""Offline release manager tests. All workspaces live under the checkout's .work."""

from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools import build, lifecycle as manager


def digest(raw):
    return sha256(raw).hexdigest()


def directory_link(folder, link):
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(folder), str(link))
    else:
        link.symlink_to(folder, target_is_directory=True)


# Exit only this disposable test process at controlled filesystem boundaries.
# A real abrupt exit exercises persistent recovery without running finally blocks.
CRASH = """
from pathlib import Path
import os
import sys
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import lifecycle as manager
root, archive, digest, event = Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], sys.argv[5]
if event == "stage":
    def stop(stage, files):
        manager._write_new(stage / "LICENSE", files["LICENSE"])
        os._exit(77)
    manager._stage_files = stop
elif event == "rename":
    save = manager._save
    def stop(root, state):
        if state["installed"] and state["pending"] is None:
            os._exit(77)
        save(root, state)
    manager._save = stop
elif event == "detach":
    rename = Path.rename
    def stop(self, target):
        rename(self, target)
        if self.name == "LICENSE":
            os._exit(77)
    Path.rename = stop
elif event == "dispose":
    manager._discard = lambda *args: os._exit(77)
else:
    raise AssertionError(event)
if event in ("stage", "rename"):
    manager.install(root, archive, digest=digest)
else:
    manager.uninstall(root, manager.VERSION)
"""


class Lifecycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = manager._path(build.ROOT / ".work" / "distribution")
        scratch.mkdir(parents=True, exist_ok=True)
        workspace = tempfile.TemporaryDirectory(dir=scratch, prefix="lifecycle ")
        cls.addClassCleanup(workspace.cleanup)
        cls.work = Path(workspace.name)
        cls.launch = [sys.executable, "-I", "-S", "-B", "-X", "utf8"]
        cls.script = build.ROOT / "tools" / "lifecycle.py"
        # Compile the actual CLI and models from this checkout. Never depend
        # on a local dist directory or the availability of GitHub artifacts.
        packages = build.artifacts(build.ROOT)
        cls.archive = cls.work / f"kinet-{manager.VERSION}-portable.zip"
        cls.archive.write_bytes(packages[cls.archive.name])
        cls.sums = cls.work / "SHA256SUMS"
        cls.sums.write_bytes(packages["SHA256SUMS"])
        cls.sha = digest(cls.archive.read_bytes())
        # A synthetic version-labelled fixture isolates previous-slot policy.
        # It is a fresh build of the current code, not the historical release.
        files = manager._zip(cls.archive.read_bytes())
        app = manager._zip(files["kinet.pyz"], app=True)
        for name in manager.DESK:
            del app[name]
        app["kinet/__init__.py"] = b'__version__ = "0.1.0"\n'
        files["kinet.pyz"] = build._archive(app, executable=True)
        cls.older = cls.work / "kinet-0.1.0-portable.zip"
        cls.older.write_bytes(build._archive(files))
        cls.older_sha = digest(cls.older.read_bytes())

    def setUp(self):
        parent = self.work
        if os.name == "nt" and not str(parent).startswith("\\\\?\\"):
            # Keep the cleanup handle long-path capable, even for failed tests.
            parent = Path("\\\\?\\" + str(parent))
        case = tempfile.TemporaryDirectory(dir=parent, prefix="case-")
        self.addCleanup(case.cleanup)
        self.case = Path(case.name)
        self.root = self.case / "Kinet 版本 管理"

    def _cli(self, *args, expected=0, stdin=""):
        result = subprocess.run(
            [*self.launch, self.script, "--root", self.root, *args], cwd=build.ROOT,
            input=stdin, capture_output=True, encoding="utf-8", timeout=180,
        )
        self.assertEqual(result.returncode, expected, result.stderr)
        return result

    def _install(self):
        return manager.install(self.root, self.archive, checksums=self.sums)

    def _crash(self, event):
        result = subprocess.run(
            [*self.launch, "-c", CRASH, self.script, self.root, self.archive, self.sha, event],
            cwd=build.ROOT, capture_output=True, timeout=60,
        )
        self.assertEqual(result.returncode, 77, result.stderr)

    def test_plan_and_cancel_do_not_create_anything(self):
        args = [self.archive, "--checksums", self.sums]
        plan = json.loads(self._cli("plan", *args).stdout)
        self.assertFalse(plan["integration"]["applied"])
        self.assertFalse(any(plan["integration"]["requested"].values()))
        custom = json.loads(self._cli("plan", *args, "--option", "menu").stdout)
        self.assertTrue(custom["integration"]["requested"]["menu"])
        self.assertFalse(custom["integration"]["applied"])
        self._cli("install", *args, "--confirm", "--activate", stdin="n\n", expected=130)
        self.assertEqual(list(self.case.iterdir()), [])

    def test_release_trust_is_scoped_and_non_executable(self):
        wrong = self.case / "wrong"
        wrong.write_text(f"{self.sha}  other.zip\n", encoding="ascii")
        with self.assertRaises(ValueError):
            manager.install(self.root, self.archive, checksums=wrong)
        wrong.write_bytes(self.sums.read_bytes() * 2)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            manager.install(self.root, self.archive, checksums=wrong)
        with self.assertRaisesRegex(ValueError, "historical"):
            manager.install(self.root, self.older, digest=self.older_sha)
        with self.assertRaisesRegex(ValueError, "mismatch"):
            manager.install(self.root, self.archive, digest="0" * 64)
        self.assertFalse(self.root.exists())

    def test_reject_wrong_payload_version_and_archive_paths(self):
        bad = self.case / self.archive.name
        bad.write_bytes(self.older.read_bytes())
        with self.assertRaisesRegex(ValueError, "version"):
            manager.install(self.root, bad, digest=self.older_sha)
        content = manager._zip(self.archive.read_bytes())
        content["../outside"] = content.pop("NOTICE")
        raw = build._archive(content)
        bad.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "archive member"):
            manager.install(self.root, bad, digest=digest(raw))
        self.assertFalse(self.root.exists())
        self.assertFalse((self.case / "outside").exists())

    def test_active_release_migration_rollback_and_preservation(self):
        # Substitute one test pin in this process only. The CLI still enforces
        # the immutable v0.1.0 release pins, as the preceding test demonstrates.
        with patch.dict(manager.PINS, {"0.1.0": self.older_sha}):
            first = manager.install(self.root, self.older, digest=self.older_sha, activate=True)
            self.assertEqual(first["verified"], 9)
            source = self.case / "first demo"
            cmd = manager._command(self.root, manager._state(self.root), "0.1.0")
            manager._probe(self.root, cmd, "demo", "--out", str(source),
                           "--sequences", "4", "--seconds", "3")
            before = {p.name: digest(p.read_bytes()) for p in source.iterdir()}
            self.assertEqual(self._install()["active"], "0.1.0")
            self.assertFalse(self._install()["created"])
            selected = manager.activate(self.root, manager.VERSION)
            self.assertEqual(selected["previous"], "0.1.0")
            migrated = manager.migrate(self.root, source, name="示例 42")
            self.assertEqual(migrated["source_id"], first["source_id"])
            clone = self.root / "data" / "示例 42"
            self.assertEqual(before, {p.name: digest(p.read_bytes()) for p in clone.iterdir()})
            self.assertEqual(before, {p.name: digest(p.read_bytes()) for p in source.iterdir()})
            with self.assertRaisesRegex(ValueError, "new project name"):
                manager.migrate(self.root, source, name="示例 42")
            (source / "labels.json").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                manager.migrate(self.root, source, name="bad")
            self.assertFalse((self.root / "data" / "bad").exists())
            self.assertEqual(manager.rollback(self.root)["active"], "0.1.0")
            manager.uninstall(self.root, manager.VERSION)
            with self.assertRaisesRegex(ValueError, "deactivate"):
                manager.uninstall(self.root, "0.1.0")
            manager.uninstall(self.root, "0.1.0", deactivate=True)
            self.assertEqual(before, {p.name: digest(p.read_bytes()) for p in clone.iterdir()})
            self.assertIsNone(manager.status(self.root)["active"])

    def test_no_switch_on_failed_acceptance(self):
        with patch.dict(manager.PINS, {"0.1.0": self.older_sha}):
            manager.install(self.root, self.older, digest=self.older_sha, activate=True)
            files = manager._zip(self.archive.read_bytes())
            app = manager._zip(files["kinet.pyz"], app=True)
            app["kinet/__main__.py"] = b"raise SystemExit(2)\n"
            files["kinet.pyz"] = build._archive(app, executable=True)
            bad = self.case / self.archive.name
            bad.write_bytes(build._archive(files))
            with self.assertRaisesRegex(ValueError, "self-check"):
                manager.install(self.root, bad, digest=digest(bad.read_bytes()), activate=True)
            self.assertEqual(manager.status(self.root)["active"], "0.1.0")
            with self.assertRaisesRegex(ValueError, "different contents"):
                self._install()

    def test_long_path_cli_and_data_alias(self):
        self.root = self.root.joinpath(*(["演示 " + "abcd" * 11] * 5))
        if os.name == "nt":
            self.root = Path(str(self.root).removeprefix("\\\\?\\"))
        self.assertGreater(len(str(self.root)), 260)
        result = self._cli("install", self.archive, "--sha256", self.sha, "--activate")
        self.assertEqual(json.loads(result.stdout)["verified"], 9)
        self.assertEqual(self._cli("run", "--", "--version").stdout.strip(), "Kinet " + manager.VERSION)
        self._cli("run", "--", "record", "--out", "@data/capture.json", "--seconds", "1",
                  "--sequences", "2")
        root = manager._path(self.root)
        self.assertTrue((root / "data" / "capture.json").is_file())
        with self.assertRaisesRegex(ValueError, "relative path"):
            manager._argument(root, "@data/../outside")
        self.assertFalse((root / "programs" / manager.VERSION / "capture.json").exists())
        self._cli("uninstall", manager.VERSION, "--deactivate")
        self.assertGreater((root / "data" / "capture.json").stat().st_size, 0)

    def test_real_process_recovery_before_and_after_commit(self):
        for event, pending, installed in (
                ("stage", "add", False), ("rename", "add", True),
                ("detach", "detach", True), ("dispose", "dispose", False)):
            with self.subTest(event=event):
                self._crash(event)
                self.assertEqual(manager.status(self.root)["pending"], pending)
                with self.assertRaisesRegex(ValueError, "recover first"):
                    self._install()
                self.assertTrue(json.loads(self._cli("recover").stdout)["recovered"])
                self.assertFalse(manager.recover(self.root)["recovered"])
                self.assertEqual(manager.VERSION in manager.status(self.root)["installed"], installed)
                if installed:
                    self.assertFalse(self._install()["created"])
                self.assertFalse(any(p.name.startswith(".tx-")
                                     for p in (self.root / "programs").iterdir()))

    def test_interrupt_and_disk_error_preserve_earlier_state(self):
        for failure in (KeyboardInterrupt(), OSError("simulated disk full")):
            with self.subTest(interruption=type(failure).__name__):
                with patch.object(manager, "_stage_files", side_effect=failure):
                    with self.assertRaises(type(failure)):
                        self._install()
                status = manager.status(self.root)
                self.assertEqual(status["installed"], {})
                self.assertIsNone(status["pending"])
                self.assertEqual(list((self.root / "programs").iterdir()), [])
        self.assertTrue(self._install()["created"])

    def test_second_process_is_refused_and_lock_releases(self):
        self._install()
        with manager._locked(self.root):
            child = self._cli("install", self.archive, "--sha256", self.sha, expected=1)
            self.assertIn("manager busy", child.stderr)
        self.assertFalse(self._install()["created"])

    def test_reject_unmanaged_root_and_links(self):
        self.root.mkdir()
        note = self.root / "keep"
        note.write_bytes(b"original")
        with self.assertRaisesRegex(ValueError, "empty"):
            self._install()
        self.assertEqual(list(self.root.iterdir()), [note])
        link = self.case / "link"
        directory_link(self.root, link)
        with self.assertRaisesRegex(ValueError, "links"):
            manager.install(link / "elsewhere", self.archive, digest=self.sha)
        self.assertEqual(list(self.root.iterdir()), [note])

    def test_uninstall_retains_unknown_objects_and_separate_user_state(self):
        self._install()
        app = self.root / "programs" / manager.VERSION
        extra = [app / "notes", self.root / "config" / "custom", self.root / "cache" / "keep",
                 self.root / "data" / "recording.json"]
        for path in extra:
            path.write_bytes(b"owned by the user")
        (app / "runtime").mkdir()
        directory_link(self.root / "data", app / "user-link")
        result = manager.uninstall(self.root, manager.VERSION)
        self.assertTrue(result["kept_other_files"])
        self.assertEqual({p.name for p in app.iterdir()}, {"runtime", "user-link", "notes"})
        self.assertTrue(all(path.read_bytes() == b"owned by the user" for path in extra))

    def test_changed_program_or_edited_receipt_blocks_uninstall(self):
        self._install()
        app = self.root / "programs" / manager.VERSION
        content = (app / "kinet.sh").read_bytes()
        (app / "kinet.sh").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "installed file changed"):
            manager.uninstall(self.root, manager.VERSION)
        self.assertEqual({p.name for p in app.iterdir()}, manager.PORTABLE)
        (app / "kinet.sh").write_bytes(content)
        original = manager._state(self.root)
        files = original["installed"][manager.VERSION]["files"]
        files["../../user.txt"] = files.pop("NOTICE")
        # Deliberately recompute the envelope digest to exercise the independent
        # fixed path allowlist rather than just the accidental damage check.
        manager._save(self.root, original)
        with self.assertRaisesRegex(ValueError, "portable files"):
            manager.uninstall(self.root, manager.VERSION)
        self.assertEqual({p.name for p in app.iterdir()}, manager.PORTABLE)

    def test_hard_linked_or_damaged_state_is_never_replaced(self):
        self._install()
        state = self.root / manager.STATE
        copy = self.root / "config" / "alias"
        copy.hardlink_to(state)
        with self.assertRaisesRegex(ValueError, "no other links"):
            self._install()
        copy.unlink()
        data = json.loads(state.read_bytes())
        data["digest"] = "0" * 64
        state.write_bytes(manager._json(data))
        with self.assertRaisesRegex(ValueError, "state digest"):
            self._install()
        self.assertEqual(manager._json(data), state.read_bytes())
