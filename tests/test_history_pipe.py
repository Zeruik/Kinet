"""A closed consumer must not be counted as successful history delivery."""
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from kinet import cli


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

    def test_live_pipe_and_regular_file(self):
        root = Path(__file__).resolve().parents[1]
        path = root / "examples" / "figure-eight.csv"
        data = path.read_bytes()
        pin = hashlib.sha256(data).hexdigest()
        scratch = root / ".work"
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as tmp:
            for flag in ("-SB", "-SBu"):
                for args in (["inspect", path, "--preflight"],
                             ["replay", path, "--speed", "0", "--limit", "1",
                              "--history", "kinet.history/1", pin]):
                    with self.subTest(flag=flag, command=args[0]):
                        cmd = [sys.executable, flag, "-m", "kinet", *args]
                        live = subprocess.run(cmd, cwd=root, capture_output=True, timeout=15)
                        dest = Path(tmp) / "redirected.json"
                        with dest.open("wb") as stream:
                            redirected = subprocess.run(cmd, cwd=root, stdout=stream,
                                                        stderr=subprocess.PIPE, timeout=15)
                        for result in (live, redirected):
                            self.assertEqual((result.returncode, result.stderr), (0, b""))
                        self.assertEqual(dest.read_bytes(), live.stdout)
                        self.assertEqual(json.loads(live.stdout)["file_sha256"], pin)
        self.assertEqual(path.read_bytes(), data)

    def test_einval_is_scoped_to_output_pipe(self):
        # Inject CRT-style failures. Real OS pipes are tested separately above.
        args = ["inspect", "unused.json", "--preflight"]
        for mode, number, expected in ((stat.S_IFIFO, errno.EINVAL, 3),
                                       (stat.S_IFREG, errno.EINVAL, 2),
                                       (stat.S_IFIFO, errno.ENOSPC, 2)):
            for operation in ("write", "flush"):
                with self.subTest(mode=mode, operation=operation, number=number):
                    output = Mock(spec=["write", "flush", "fileno"])
                    output.fileno.return_value = 1
                    getattr(output, operation).side_effect = OSError(number, "injected")
                    errors = io.StringIO()
                    with patch.object(cli, "preflight", return_value={}), \
                            patch.object(sys, "platform", "win32"), \
                            patch.object(sys, "__stdout__", output), \
                            patch.object(sys, "stdout", output), \
                            patch.object(sys, "stderr", errors), \
                            patch.object(os, "fstat", return_value=Mock(st_mode=mode)):
                        code = cli.main(args)
                    self.assertEqual(code, expected)
                    if expected == 3:
                        self.assertIn("discard", errors.getvalue())
                    else:
                        self.assertIn(f"error ({number})", errors.getvalue())
                        self.assertNotIn("discard", errors.getvalue())

    def test_input_einval_never_means_output_interrupted(self):
        errors = io.StringIO()
        with patch.object(cli, "preflight", side_effect=OSError(errno.EINVAL, "input")), \
                patch.object(sys, "stderr", errors), \
                patch.object(cli, "_windows_pipe_error") as classify:
            code = cli.main(["inspect", "unused.json", "--preflight"])
        classify.assert_not_called()
        self.assertEqual(code, 2)
        self.assertIn(f"error ({errno.EINVAL})", errors.getvalue())
        self.assertNotIn("discard", errors.getvalue())

    def test_plain_replay_broken_pipe_keeps_existing_exit(self):
        root = Path(__file__).resolve().parents[1]
        reader, writer = os.pipe()
        os.close(reader)
        with os.fdopen(writer, "wb") as sink:
            result = subprocess.run(
                [sys.executable, "-SBu", "-m", "kinet", "replay", "examples/figure-eight.csv",
                 "--speed", "0", "--limit", "1"],
                cwd=root, stdout=sink, stderr=subprocess.PIPE, timeout=15)
        # Plain replay retains the pre-existing OS-specific handling.
        if sys.platform == "win32" and result.returncode == 2:
            self.assertIn(b"file or local service error (22)", result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(b"discard", result.stderr)

    def test_unverified_stdout_does_not_reclassify_einval(self):
        exc = OSError(errno.EINVAL, "injected")
        stream = Mock()
        with patch.object(sys, "platform", "win32"), patch.object(os, "fstat") as stat_call:
            self.assertFalse(cli._windows_pipe_error(exc, stream))
            with patch.object(sys, "__stdout__", stream):
                stream.fileno.return_value = 2
                self.assertFalse(cli._windows_pipe_error(exc, stream))
                stat_call.assert_not_called()
                stream.fileno.return_value = 1
                stat_call.side_effect = OSError(errno.EBADF, "invalid fd")
                self.assertFalse(cli._windows_pipe_error(exc, stream))
