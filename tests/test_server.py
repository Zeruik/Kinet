"""Run a real loopback HTTP server and exercise the client-facing protocol."""

import http.client
import json
import threading
import unittest

from kinet import server, synthetic
from kinet.workspace import encode


class DesktopServer(unittest.TestCase):
    def setUp(self):
        self.app = server.LocalServer(synthetic.generate(71, 3, 1.5))
        self.worker = threading.Thread(target=self.app.serve_forever, args=(.02,), daemon=True)
        self.worker.start()
        self.headers = {"Origin": self.app.origin, "X-Kinet": self.app.token,
                        "Content-Type": "application/json"}
        self.addCleanup(self.close)

    def close(self):
        self.app.shutdown()
        self.app.server_close()
        self.worker.join(timeout=5)
        self.assertFalse(self.worker.is_alive())

    def request(self, method, route, data=None, **headers):
        c = http.client.HTTPConnection(*self.app.server_address, timeout=20)
        try:
            c.request(method, route, body=data, headers=headers)
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            c.close()

    def call(self, action, expected=200, generation=0, **kwargs):
        data = encode({"generation": generation, **kwargs}).encode()
        status, headers, raw = self.request("POST", "/api/" + action, data, **self.headers)
        self.assertEqual(status, expected, raw[:140])
        self.assertEqual(headers["Cache-Control"], "no-store")
        return json.loads(raw)

    def test_only_explicit_loopback_assets_and_no_secrets(self):
        self.assertEqual(self.app.server_address[0], "127.0.0.1")
        self.assertIn("/#", self.app.url)
        for path in server.ASSETS:
            status, headers, data = self.request("GET", path)
            self.assertEqual(status, 200)
            self.assertNotIn(self.app.token.encode(), data)
            self.assertNotIn(b"data:application/", data)
            self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
            self.assertEqual(headers["Referrer-Policy"], "no-referrer")
            self.assertNotIn("Access-Control-Allow-Origin", headers)
        for path in ("/api/summary", "/../README.md", "/.git/config", "/index.html?text=1"):
            self.assertEqual(self.request("GET", path)[0], 404)
        self.assertEqual(self.request("GET", "/", Host="example.invalid")[0], 404)

    def test_session_requires_token_origin_media_type_and_bounded_length(self):
        for change in ({"X-Kinet": "bad"}, {"Origin": "null"}, {"Host": "example.invalid"},
                       {"Content-Type": "text/plain"}, {"Origin": "https://example.invalid"}):
            headers = {**self.headers, **change}
            response = self.request("POST", "/api/summary", b"{}", **headers)
            self.assertEqual(response[0], 403)
        headers = {**self.headers, "Content-Length": str(server.MAX_REQUEST + 1)}
        self.assertEqual(self.request("POST", "/api/load", b"{}", **headers)[0], 413)
        for raw in (b"[]", b"{", b"null", b'{"k":1,"k":0}', b'{"k":NaN}'):
            self.assertEqual(self.request("POST", "/api/load", raw, **self.headers)[0], 422)
        self.assertEqual(self.call("summary")["generation"], 0)

    def test_rejected_posts_return_http_errors_and_leave_session_intact(self):
        # A client may have started sending its body before it sees rejection.
        # It must not have to retry to receive a useful status and message.
        for i in range(24):
            denied = {"Origin": "null"} if i % 2 == 0 else {
                "Content-Length": str(server.MAX_REQUEST + 1)
            }
            headers = {**self.headers, **denied}
            status, _, data = self.request("POST", "/api/load", b"{}", **headers)
            self.assertEqual(status, 403 if i % 2 == 0 else 413)
            self.assertIn("error", json.loads(data))
        self.assertEqual(self.call("summary")["generation"], 0)

    def test_failed_load_and_stale_revisions_cannot_replace_current_work(self):
        before = self.call("summary")
        file = {"schema": "kinet.labels/1", "source_id": before["source_id"], "labels": [
            {"seq": "S001", "start_ns": 0, "end_ns": 10, "text": "turn 转向"}]}
        self.call("labels", raw=encode(file), revision=0)
        self.call("labels", 422, file=file, revision=0)
        self.call("labels", 422, raw='{"labels":[],"labels":[]}', revision=1)
        self.call("load", 422, kind="csv", text="unexpected", revision=1)
        self.call("generate", 422, revision=0, seed=1, sequences=2, seconds=1)
        self.assertEqual(self.call("export", item="labels"), file)
        self.assertEqual(self.call("summary")["source_id"], before["source_id"])
        current = self.call("generate", revision=1, seed=1, sequences=2, seconds=1)
        self.assertEqual(current["labels"], [])
        self.assertEqual(current["generation"], 1)
        self.call("train", 422)
        self.call("infer", 422, generation=1, seq="S001", index=5)
        self.call("sequence", 422, generation=1, seq="n/a")

    def test_train_export_check_and_reimport(self):
        self.call("export", 422, item="bundle")
        split = self.call("split")
        report = self.call("train")
        self.assertEqual(split["counts"]["test"], len(report["samples"]))
        bundle = self.call("export", item="bundle")
        self.assertEqual(self.call("bundle", bundle=encode(bundle))["sha256"], bundle["sha256"])
        result = self.call("infer", seq="S001", index=5)
        other = self.call("infer", seq="S001", index=5, bundle=encode(bundle))
        self.assertEqual(result, other)
        bundle["bias"][0] += 5
        self.call("infer", 422, seq="S001", index=5, bundle=encode(bundle))
        self.call("bundle", 422, bundle="null")
        self.assertEqual(result, self.call("infer", seq="S001", index=5))

    def test_inspector_explains_selected_packet_and_rejects_empty_slots(self):
        f = self.call("sequence", seq="S001")["frames"][10]
        for name in ("imu", "encoder", "vision", "telemetry"):
            data = self.call("inspect", seq="S001", index=10, stream=name)
            packet = data["packet"]
            self.assertEqual(packet["n"], f["latest_n"][name])
            self.assertLessEqual(packet["received_ns"], f["t_ns"])
            self.assertEqual(data["age_ns"], f["t_ns"] - packet["t_ns"])
            self.assertNotIn("gray8", packet["values"])
        self.assertIsNone(self.call("inspect", seq="S001", index=0, stream="vision")["packet"])
        self.call("inspect", 422, seq="S001", index=-1, stream="vision")
        self.call("inspect", 422, seq="S001", index=0, stream="unknown")

    def test_stop_requires_fresh_explicit_confirmation(self):
        self.call("stop", 422, confirm=False, revision=0)
        self.call("stop", 422, confirm=True, revision=1)
        self.assertTrue(self.call("stop", confirm=True, revision=0)["stopped"])
        self.worker.join(timeout=5)
        self.assertFalse(self.worker.is_alive())
