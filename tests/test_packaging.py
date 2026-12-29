"""Build, verify, install and execute a release from a clean source checkout."""

from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from kinet import __version__, bench
from tools import build, install


class PortablePackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parent = install.checked(build.ROOT / ".work" / "distribution")
        parent.mkdir(parents=True, exist_ok=True)
        workspace = tempfile.TemporaryDirectory(dir=parent, prefix="Kinet release ")
        cls.addClassCleanup(workspace.cleanup)
        cls.root = Path(workspace.name)
        cls.dist = cls.root / "dist"
        build.build(build.ROOT, cls.dist)

    def setUp(self):
        # Never modify the reference distribution when testing damaged downloads.
        case = self.root / self._testMethodName
        case.mkdir()
        self.sums = case / "SHA256SUMS"
        self.archive = case / install.PORTABLE
        for file in (self.sums, self.archive):
            file.write_bytes((self.dist / file.name).read_bytes())
        self.target = case / "a folder" / "Kinet \u5de5\u5177"

    def _install(self):
        return install.install(self.archive, self.sums, self.target)

    def _run(self, *cmd):
        return subprocess.run(
            cmd, cwd=self.root, capture_output=True, encoding="utf-8", timeout=120, check=True
        ).stdout

    def test_same_bytes_across_build_folders_and_exact_public_contents(self):
        other = build.build(build.ROOT, self.root / "another folder")
        for name in ["SHA256SUMS", "install.py", install.PORTABLE, f"kinet-{__version__}.pyz"]:
            self.assertEqual((self.dist / name).read_bytes(), (other.parent / name).read_bytes())
        for line in self.sums.read_text("ascii").splitlines():
            checksum, name = line.split("  ")
            self.assertEqual(checksum, hashlib.sha256((self.dist / name).read_bytes()).hexdigest())
        content = install.verified_files(self.archive, self.sums)
        self.assertEqual(content["kinet.pyz"], (self.dist / f"kinet-{__version__}.pyz").read_bytes())
        with ZipFile(io.BytesIO(content["kinet.pyz"])) as app:
            self.assertEqual(sorted(app.namelist()), sorted(install.APP_MEMBERS))
            self.assertIsNone(app.testzip())
            for name in build.SOURCES:
                self.assertEqual(app.read(name), build._text(build.ROOT / name))

    def test_standalone_installer_and_both_native_launchers(self):
        script = self.dist / "install.py"
        command = (sys.executable, "-I", "-S", "-B", "-X", "utf8")
        output = self._run(*command, script, str(self.archive), "--checksums", self.sums,
                           "--target", self.target)
        self.assertIn("installed", output)
        self.assertIn("already verified", self._run(*command, script, "--target", self.target))
        self.assertIn(__version__, self._run(*command, self.target / "kinet.pyz", "--version"))
        if os.name == "nt":
            cli = [str(self.target / "kinet.cmd")]
            desktop = [str(self.target / "Kinet-Desktop.cmd")]
        else:
            cli = ["sh", self.target / "kinet.sh"]
            desktop = ["sh", self.target / "Kinet-Desktop.sh"]
        self.assertIn(__version__, self._run(*cli, "--version"))
        self.assertIn("desktop", self._run(*desktop, "--help"))
        directory = "sample run"
        result = json.loads(self._run(*cli, "demo", "--out", directory, "--sequences", "4",
                                      "--seconds", "3"))
        self.assertGreater(result["events"], result["frames"])
        self.assertGreater(result["metrics"]["test_samples"], 0)
        self.assertEqual(result, json.loads(self._run(*cli, "verify", directory)))

    def test_restart_move_uninstall_and_reinstall_with_data_retained(self):
        self._install()
        moved = self.target.parent / "迁移 Kinet"
        self.target.rename(moved)
        data = moved / "project"
        data.mkdir()
        (data / "notes.txt").write_bytes(b"retain me")
        for _ in range(2):
            self.assertIn(__version__, self._run(sys.executable, "-I", "-B", moved / "kinet.pyz",
                                                "--version"))
        answer = self._run(sys.executable, "-I", "-B", self.dist / "install.py",
                           "--uninstall", "--target", moved)
        self.assertIn("retained", answer)
        self.assertEqual(list(moved.iterdir()), [data])
        self.assertEqual((data / "notes.txt").read_bytes(), b"retain me")
        self.assertTrue(self._install())
        self.assertTrue(install.uninstall(self.archive, self.sums, self.target))
        self.assertFalse(self.target.exists())

    def test_uninstall_rejects_modified_app_and_rolls_back_interrupted_move(self):
        self._install()
        saved = {f.name: f.read_bytes() for f in self.target.iterdir()}
        file = self.target / "kinet.pyz"
        file.write_bytes(b"changed by owner")
        with self.assertRaises(ValueError):
            install.uninstall(self.archive, self.sums, self.target)
        self.assertEqual(file.read_bytes(), b"changed by owner")
        file.write_bytes(saved[file.name])
        rename = Path.rename
        count = 0

        def interrupt(source, destination):
            nonlocal count
            count += 1
            if count == 4:
                raise KeyboardInterrupt()
            return rename(source, destination)

        with patch.object(Path, "rename", interrupt), self.assertRaises(KeyboardInterrupt):
            install.uninstall(self.archive, self.sums, self.target)
        self.assertEqual(saved, {f.name: f.read_bytes() for f in self.target.iterdir()})

    def test_long_custom_path_without_system_policy_changes(self):
        base = self.target.parent
        self.target = base.joinpath(*[f"application location {i} 中文 data" for i in range(9)])
        self.assertGreater(len(str(self.target)), 260)
        self.assertTrue(self._install())
        app = install.destination(self.target) / "kinet.pyz"
        self.assertIn(__version__, self._run(sys.executable, "-I", "-S", "-B", app, "--version"))
        self.assertTrue(install.uninstall(self.archive, self.sums, self.target))
        self.assertFalse(app.exists())
        # Only the empty test-specific parent directories are removed.
        for level in range(8, -1, -1):
            folder = base.joinpath(*[f"application location {i} 中文 data" for i in range(level)])
            if level and install.destination(folder).exists():
                install.destination(folder).rmdir()

    def test_desktop_can_read_each_resource_from_zipapp(self):
        script = """
import hashlib
from importlib.resources import files
import json
import sys
sys.path.insert(0, sys.argv[1])
from kinet.server import ASSETS
assets = files("kinet").joinpath("web")
print(json.dumps({name: hashlib.sha256(assets.joinpath(name).read_bytes()).hexdigest()
                  for name in ({n for n, _ in ASSETS.values()} | {"observation-core.js","observation-editor.js"})}))
"""
        app = self.dist / f"kinet-{__version__}.pyz"
        observed = self._run(sys.executable, "-I", "-S", "-B", "-c", script, app)
        expected = {
            name: hashlib.sha256(build._text(build.ROOT / "kinet" / "web" / name)).hexdigest()
            for name in install.WEB
        }
        self.assertEqual(json.loads(observed), expected)

    def test_interrupted_install_leaves_no_partial_target_and_can_retry(self):
        with patch.object(Path, "rename", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self._install()
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.target.parent.iterdir()), [])
        self.assertTrue(self._install())

    def test_refuse_modified_target_without_replacing_any_files(self):
        self.assertTrue(self._install())
        self.assertFalse(self._install())
        changed = self.target / "START.md"
        changed.write_bytes(b"local changes")
        original = (self.target / "kinet.pyz").read_bytes()
        with self.assertRaises(ValueError):
            self._install()
        self.assertEqual(changed.read_bytes(), b"local changes")
        self.assertEqual((self.target / "kinet.pyz").read_bytes(), original)
        extra = self.target / "custom.txt"
        extra.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            self._install()
        self.assertEqual(extra.read_bytes(), b"keep")

    def test_reject_corruption_and_ambiguous_checksums_before_creating_target(self):
        sums = self.sums.read_bytes()
        self.sums.write_bytes(sums + sums)
        with self.assertRaisesRegex(ValueError, "exactly one"):
            self._install()
        self.sums.write_bytes(sums)
        self.archive.write_bytes(self.archive.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self._install()
        self.assertFalse(self.target.parent.exists())
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", self.dist / "install.py", self.archive,
             "--target", self.target], cwd=self.root, capture_output=True, encoding="utf-8",
            timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("SHA-256 mismatch", result.stderr)
        self.assertNotIn(str(self.root), result.stderr)
        self.assertFalse(self.target.parent.exists())

    def test_reject_traversal_even_with_a_matching_manifest(self):
        contents = install.verified_files(self.archive, self.sums)
        contents["../unwanted"] = contents.pop("START.md")
        payload = build._archive(contents)
        self.archive.write_bytes(payload)
        self.sums.write_text(f"{hashlib.sha256(payload).hexdigest()}  {self.archive.name}\n",
                             encoding="ascii")
        with self.assertRaisesRegex(ValueError, "invalid"):
            self._install()
        self.assertFalse(self.target.parent.exists())
        self.assertFalse((self.archive.parent / "unwanted").exists())

    def test_reject_unlisted_inner_application_files(self):
        contents = install.verified_files(self.archive, self.sums)
        with ZipFile(io.BytesIO(contents["kinet.pyz"])) as app:
            files = {name: app.read(name) for name in app.namelist()}
        files["kinet/web/local.txt"] = b"unlisted"
        contents["kinet.pyz"] = build._archive(files, executable=True)
        payload = build._archive(contents)
        self.archive.write_bytes(payload)
        self.sums.write_text(f"{hashlib.sha256(payload).hexdigest()}  {self.archive.name}\n",
                             encoding="ascii")
        with self.assertRaisesRegex(ValueError, "number of files"):
            self._install()
        self.assertFalse(self.target.parent.exists())

    def test_reject_linked_input(self):
        # Hard links need no Windows developer mode or administrator privileges.
        linked = self.archive.parent / "alias.zip"
        linked.hardlink_to(self.archive)
        with self.assertRaisesRegex(ValueError, "single, regular"):
            self._install()
        self.assertFalse(self.target.parent.exists())

    def test_reject_linked_destination(self):
        location = self.archive.parent / "separate"
        location.mkdir()
        link = self.archive.parent / "link"
        if os.name == "nt":
            # A real junction exercises the Windows reparse guard without
            # asking for symlink privileges or changing developer mode.
            import _winapi
            _winapi.CreateJunction(str(location), str(link))
        else:
            link.symlink_to(location, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "links"):
            install.install(self.archive, self.sums, link / "app")
        self.assertEqual(list(location.iterdir()), [])

    def test_build_does_not_write_to_the_source_tree(self):
        with self.assertRaisesRegex(ValueError, "build under"):
            build.build(build.ROOT, build.ROOT / "kinet")


class Measurements(unittest.TestCase):
    def test_live_pipeline_timing_and_memory(self):
        report = bench.measure()
        json.dumps(report, allow_nan=False)
        self.assertEqual(report["kinet"], __version__)
        self.assertGreater(report["source"]["events"], report["source"]["frames"])
        self.assertGreater(report["source"]["frames"], 0)
        for stage in ("immediate_events", "parse_align_frames"):
            self.assertGreater(report[stage]["items_per_s"], 0)
            self.assertEqual(len(report[stage]["runs_ms"]), 5)
        for stats in (report["paced_replay"]["abs_schedule_error"], report["software_predict"]):
            self.assertGreater(stats["count"], 1)
            self.assertLessEqual(0, stats["p50_us"])
            self.assertLessEqual(stats["p50_us"], stats["p95_us"])
            self.assertLessEqual(stats["p95_us"], stats["max_us"])
        # This must actually wait for the sequence, not just time a tight loop.
        self.assertGreater(report["paced_replay"]["elapsed_ms"], 900)
        memory = report["parse_align_tracemalloc"]
        if memory["peak_bytes"] is None:
            self.assertIn("already active", memory["reason"])
        else:
            self.assertGreater(memory["peak_bytes"], 0)
