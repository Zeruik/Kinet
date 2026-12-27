"""Authenticated loopback application. There is no API for opening host paths."""

from __future__ import annotations

import hmac
import secrets
import socket
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

from . import __version__, core, runtime, synthetic
from .workspace import MAX_BYTES, Workspace, decode, encode

ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/locale.js": ("locale.js", "text/javascript; charset=utf-8"),
    "/plots.js": ("plots.js", "text/javascript; charset=utf-8"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}
MAX_REQUEST = MAX_BYTES * 2 + 4096
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
       "connect-src 'self'; font-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
       "form-action 'none'; object-src 'none'")


class Session:
    def __init__(self, recording):
        self.ws = Workspace(recording)
        self.generation = 0
        self.lock = threading.Lock()

    def summary(self):
        return {**self.ws.summary(), "generation": self.generation}

    def request(self, action: str, body: dict):
        if type(body) is not dict:
            raise ValueError("Expected a JSON object.")
        if action == "summary":
            return self.summary()
        if type(body.get("generation")) is not int or body["generation"] != self.generation:
            raise ValueError("The recording changed in another tab. Reload this page.")
        ws = self.ws
        if action == "stop":
            if (type(body.get("revision")) is not int or body["revision"] != ws.revision
                    or body.get("confirm") is not True):
                raise ValueError("Confirm the current session before stopping.")
            return {"stopped": True}
        if action == "inspect":
            return ws.inspect(body.get("seq"), body.get("index"), body.get("stream"))
        if action == "sequence":
            return {"frames": ws.group(body.get("seq"))}
        if action == "labels":
            incoming = body.get("file")
            if "raw" in body:
                if type(body["raw"]) is not str or len(body["raw"]) > 1024 * 1024:
                    raise ValueError("Invalid label file.")
                incoming = decode(body["raw"])
            return ws.replace_labels(incoming, body.get("revision"))
        if action == "bundle":
            raw = body.get("bundle")
            if type(raw) is not str or len(raw) > 64 * 1024:
                raise ValueError("Expected a deployment bundle under 64 KiB.")
            bundle = decode(raw)
            runtime.validate(bundle)
            return {"sha256": bundle["sha256"]}
        if action == "split":
            return ws.split()
        if action == "train":
            return ws.report
        if action == "infer":
            raw = body.get("bundle")
            if raw is not None:
                if type(raw) is not str or len(raw) > 64 * 1024:
                    raise ValueError("Select a Kinet deployment bundle under 64 KiB.")
                bundle = decode(raw)
                runtime.validate(bundle)
            else:
                bundle = None
            return ws.infer(body.get("seq"), body.get("index"), bundle)
        if action == "export":
            return ws.export(body.get("item"))
        if action in ("load", "generate"):
            if type(body.get("revision")) is not int or body["revision"] != ws.revision:
                raise ValueError("Labels changed. Export them before replacing this recording.")
            if action == "load":
                raw, fmt = body.get("text"), body.get("kind")
                if type(raw) is not str or fmt not in ("json", "csv"):
                    raise ValueError("Select a Kinet JSON or CSV recording.")
                if len(raw.encode("utf-8")) > MAX_BYTES:
                    raise ValueError("Maximum recording size is 16 MiB.")
                recording = core.loads(raw, fmt)
            else:
                recording = synthetic.generate(
                    seed=body.get("seed"), sequences=body.get("sequences"),
                    seconds=body.get("seconds"),
                )
            # Validate and derive the next view before discarding the previous state.
            candidate = Workspace(recording)
            self.ws = candidate
            self.generation += 1
            return self.summary()
        raise ValueError("Unknown operation.")


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 16

    def __init__(self, recording, port=0):
        if type(port) is not int or not 0 <= port <= 65535:
            raise ValueError("Choose a local port between 0 and 65535.")
        self.session = Session(recording)
        self.token = secrets.token_urlsafe(32)
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.host
        self.url = self.origin + "/#" + self.token

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(15)
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        # Never include the request, machine paths or local data in a log.
        print("Kinet: local request interrupted.", flush=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "Kinet/" + __version__
    sys_version = ""

    def log_message(self, *args):
        pass

    def send_bytes(self, status, payload, mime):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Permissions-Policy", "camera=(),microphone=(),geolocation=(),usb=(),serial=()")
        self.end_headers()
        self.wfile.write(payload)

    def respond(self, status, result):
        self.send_bytes(status, encode(result).encode("utf-8"), "application/json; charset=utf-8")

    def reject_request(self, status, message):
        # Send the error before reading any rejected content. A socket closed
        # with an unread POST can reset a Windows client before it sees the
        # response. Finish the write side and discard at most one small read.
        self.close_connection = True
        self.respond(status, {"error": message})
        try:
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(0.05)
            self.rfile.read1(64 * 1024)
        except OSError:
            pass

    def valid_host(self):
        return self.headers.get_all("Host") == [self.server.host]

    def do_GET(self):
        if not self.valid_host() or self.path not in ASSETS:
            return self.respond(404, {"error": "Not found."})
        name, mime = ASSETS[self.path]
        self.send_bytes(200, files("kinet").joinpath("web").joinpath(name).read_bytes(), mime)

    def do_POST(self):
        key = self.headers.get("X-Kinet", "")
        if (not self.valid_host() or not self.path.startswith("/api/")
                or self.headers.get_all("Origin") != [self.server.origin]
                or self.headers.get_content_type() != "application/json"
                or self.headers.get("Transfer-Encoding") is not None
                or not key.isascii() or not hmac.compare_digest(key, self.server.token)):
            return self.reject_request(403, "Open the session link in the Kinet terminal.")
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 9:
            return self.reject_request(400, "Invalid length.")
        length = int(lengths[0])
        if not 0 < length <= MAX_REQUEST:
            return self.reject_request(413, "Request is too large.")
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("Incomplete request.")
            body = decode(raw.decode("utf-8"))
            action = self.path.removeprefix("/api/")
            with self.server.session.lock:
                result = self.server.session.request(action, body)
            if action == "export":
                mime = "text/csv" if body["item"] == "csv" else "application/json"
                return self.send_bytes(200, result.encode("utf-8"), mime + "; charset=utf-8")
            self.respond(200, result)
            if action == "stop":
                self.server.shutdown()
        except (ValueError, OverflowError, RecursionError) as exc:
            self.respond(422, {"error": str(exc)[:240]})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        except Exception:
            self.respond(500, {"error": "Local operation failed. Reload the session and retry."})


def serve(recording, port: int = 0, launch: bool = True):
    with LocalServer(recording, port) as httpd:
        print(f"Kinet {__version__} · local session · Ctrl+C to stop", flush=True)
        print(httpd.url, flush=True)
        if launch:
            try:
                webbrowser.open(httpd.url, new=1)
            except (OSError, webbrowser.Error):
                print("Open the session link above in a local browser.", flush=True)
        try:
            httpd.serve_forever(poll_interval=0.2)
        except KeyboardInterrupt:
            pass
