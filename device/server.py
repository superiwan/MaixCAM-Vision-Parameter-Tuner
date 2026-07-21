"""Small dependency-free HTTP API and static web server."""

import json
import mimetypes
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .config_exporter import export_zip, profile_json, python_config
from .parameter_registry import ParameterError


class TunerHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, state, web_root):
        self.state = state
        self.web_root = os.path.abspath(web_root)
        super().__init__(address, TunerRequestHandler)


class TunerRequestHandler(BaseHTTPRequestHandler):
    server_version = "MaixVisionTuner/0.3"

    def do_GET(self):
        request = urlparse(self.path)
        if request.path == "/api/schema":
            return self._json({"parameters": self.server.state.registry.schema()})
        if request.path == "/api/state":
            return self._json(self.server.state.snapshot())
        if request.path == "/api/profile":
            return self._bytes(profile_json(self.server.state.registry), "application/json; charset=utf-8")
        if request.path == "/api/export/config.py":
            return self._download(python_config(self.server.state.registry), "vision_config.py", "text/x-python")
        if request.path == "/api/export/profile.zip":
            payload = export_zip(self.server.state.registry, self.server.state)
            return self._download(payload, "vision_profile.zip", "application/zip")
        if request.path == "/api/frame":
            view = parse_qs(request.query).get("view", ["processed"])[0]
            frame = self.server.state.frame(view)
            if frame is None:
                return self._json({"error": "preview is not ready"}, status=503)
            content_type = "image/svg+xml" if frame.lstrip().startswith(b"<svg") else "image/jpeg"
            return self._bytes(frame, content_type, cache=False)
        return self._static(request.path)

    def do_PATCH(self):
        if urlparse(self.path).path != "/api/parameters":
            return self._json({"error": "not found"}, status=404)
        try:
            body = self._read_json()
            values = self.server.state.registry.update(body.get("values"))
            return self._json({"values": values, "revision": self.server.state.registry.revision})
        except (ParameterError, ValueError, TypeError, json.JSONDecodeError) as exc:
            return self._json({"error": str(exc)}, status=400)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._read_json()
            if path == "/api/control":
                self.server.state.set_control(body.get("action"))
                return self._json(self.server.state.snapshot())
            if path == "/api/reset":
                values = self.server.state.registry.reset()
                return self._json({"values": values, "revision": self.server.state.registry.revision})
            return self._json({"error": "not found"}, status=404)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            return self._json({"error": str(exc)}, status=400)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 1024 * 1024:
            raise ValueError("request body is empty or too large")
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _static(self, path):
        relative = "index.html" if path in ("", "/") else path.lstrip("/")
        target = os.path.abspath(os.path.join(self.server.web_root, relative))
        if os.path.commonpath((self.server.web_root, target)) != self.server.web_root:
            return self._json({"error": "invalid path"}, status=400)
        if not os.path.isfile(target):
            return self._json({"error": "not found"}, status=404)
        with open(target, "rb") as handle:
            payload = handle.read()
        content_type = mimetypes.guess_type(target)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in ("application/javascript", "application/json"):
            content_type += "; charset=utf-8"
        # The tuner is updated directly on-device. Never let an old app.js or
        # style.css survive a deployment and leave visible controls unbound.
        return self._bytes(payload, content_type, cache=False)

    def _download(self, payload, filename, content_type):
        return self._bytes(payload, content_type, headers={"Content-Disposition": 'attachment; filename="%s"' % filename})

    def _json(self, body, status=200):
        return self._bytes(json.dumps(body, ensure_ascii=False).encode("utf-8"),
                           "application/json; charset=utf-8", status=status, cache=False)

    def _bytes(self, payload, content_type, status=200, headers=None, cache=True):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "public, max-age=3600" if cache else "no-store")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format_string, *args):
        # Keep the device log useful: only report API failures.
        if args and str(args[1]).startswith(("4", "5")):
            super().log_message(format_string, *args)


def start_server(state, web_root, host="0.0.0.0", port=8000):
    server = TunerHTTPServer((host, port), state, web_root)
    thread = threading.Thread(target=server.serve_forever, name="tuner-http", daemon=True)
    thread.start()
    return server
