"""Synthetic scanner probes never use real credentials or user paths."""

import unittest

from tools import audit


class Audit(unittest.TestCase):
    def test_no_raw_secrets_in_diagnostics(self):
        probes = [
            ("secret", "ghp_" + "A" * 36),
            ("session-link", "127.0.0.1:" + "3456/#" + "a" * 24),
            ("machine-path", "Q:" + "/Users" + "/example/demo"),
            ("machine-path", "/" + "home/test/demo"),
            ("machine-path", "file:" + "/" * 3 + "example"),
            ("unapproved-email", "user@" + "example.invalid"),
            ("auth-in-url", "https:" + "//someone:key@" + "example.invalid/"),
            ("private-key", "-----BEGIN " + "PRIVATE KEY-----"),
            ("assigned-secret", "client_secret=" + '"' + "a" * 24 + '"'),
        ]
        for expected, probe in probes:
            with self.subTest(rule=expected):
                result = audit.inspect_text(probe)
                self.assertIn(expected, result)
                self.assertNotIn(probe, str(result))
        self.assertEqual(audit.inspect_text(audit.CONTACT), [])
        self.assertEqual(audit.inspect_text("private", ["PRIVATE"]), ["private-term"])

    def test_deny_unsigned_file_types_and_metadata(self):
        for path in audit.SAMPLES:
            raw = (audit.ROOT / path).read_bytes()
            self.assertEqual(audit.inspect_file(path, raw), [])
            self.assertEqual(audit.inspect_file(path, raw+b" "), ["unexpected-sample"])
            self.assertEqual(audit.inspect_file(path+".bak", raw), ["unexpected-file"])
            # The indoor slot journal has a reader and session, no human subject.
            probes = ("reader", "session") if path == "examples/indoor/ordinary.jsonl" else ("subject",)
            if path.startswith("examples/tabletop/"):
                probes = ("group", "session")
            for probe in probes:
                with self.subTest(sample=path, term=probe):
                    self.assertIn(probe.encode(), raw)
                    self.assertIn("private-term", audit.inspect_file(path, raw, [probe.upper()]))
            self.assertEqual(audit.inspect_file(path, raw, ["absent-probe-for-audit"]), [])
        self.assertEqual(audit.inspect_file("data/secret.txt", b"ok"), ["unexpected-file"])
        self.assertTrue(audit.inspect_file("assets/kinet.ico", b"unknown"))
        icon = audit.ROOT / "assets" / "kinet.ico"
        self.assertTrue(audit.icon(icon.read_bytes()))
        raster = (audit.ROOT / "assets" / "kinet-light-32.png").read_bytes()
        self.assertTrue(audit.png(raster))
        self.assertFalse(audit.png(raster + b"unexpected"))
        self.assertFalse(audit.png(raster[:25]))
