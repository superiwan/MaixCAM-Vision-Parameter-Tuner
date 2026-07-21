import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from device.parameter_registry import ParameterRegistry
from device.server import TunerHTTPServer
from device.state import TunerState


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = ParameterRegistry()
        cls.state = TunerState(cls.registry)
        cls.state.publish({"processed": b"preview"}, 24.0, {"total": 10.0}, {})
        cls.server = TunerHTTPServer(("127.0.0.1", 0), cls.state, "web")
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:%s" % cls.server.server_port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def request_json(self, path, method="GET", body=None):
        payload = None if body is None else json.dumps(body).encode("utf-8")
        request = Request(self.base + path, data=payload, method=method,
                          headers={"Content-Type": "application/json"})
        with urlopen(request) as response:
            return response.status, json.load(response)

    def test_schema_endpoint(self):
        status, body = self.request_json("/api/schema")
        self.assertEqual(200, status)
        self.assertGreater(len(body["parameters"]), 20)

    def test_frontend_assets_are_not_cached(self):
        with urlopen(self.base + "/app.js?v=test") as response:
            self.assertEqual("no-store", response.headers["Cache-Control"])

    def test_parameter_hot_update(self):
        status, body = self.request_json("/api/parameters", "PATCH",
                                         {"values": {"gaussian.size": 2}})
        self.assertEqual(200, status)
        self.assertEqual(2, body["values"]["gaussian.size"])

    def test_invalid_parameter_returns_400(self):
        with self.assertRaises(HTTPError) as raised:
            self.request_json("/api/parameters", "PATCH", {"values": {"gaussian.size": 99}})
        self.assertEqual(400, raised.exception.code)

    def test_pause_and_step(self):
        _, paused = self.request_json("/api/control", "POST", {"action": "pause"})
        self.assertFalse(paused["running"])
        _, stepped = self.request_json("/api/control", "POST", {"action": "step"})
        self.assertFalse(stepped["running"])
        self.assertTrue(self.state.should_process())
        self.assertFalse(self.state.should_process())

    def test_freeze_and_unfreeze(self):
        _, frozen = self.request_json("/api/control", "POST", {"action": "freeze"})
        self.assertTrue(frozen["frozen"])
        _, live = self.request_json("/api/control", "POST", {"action": "unfreeze"})
        self.assertFalse(live["frozen"])


if __name__ == "__main__":
    unittest.main()
