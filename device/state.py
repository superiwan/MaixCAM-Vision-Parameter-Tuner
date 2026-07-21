"""Thread-safe shared state between the camera loop and HTTP handlers."""

import threading
import time


class TunerState:
    def __init__(self, registry):
        self.registry = registry
        self.lock = threading.RLock()
        self.running = True
        self.frozen = False
        self.step_requested = False
        self.frame_sequence = 0
        self.started_at = time.time()
        self.fps = 0.0
        self.camera_fps = 0.0
        self.metrics = {}
        self.stage_errors = {}
        self.last_error = None
        self.capabilities = {}
        self.frames = {}

    def snapshot(self):
        with self.lock:
            values = self.registry.values()
            return {
                "connected": True,
                "running": self.running,
                "frozen": self.frozen,
                "frame_sequence": self.frame_sequence,
                "fps": round(self.fps, 2),
                "camera_fps": 0.0 if self.frozen else round(self.camera_fps, 2),
                "resolution": "%s×%s" % (values["camera.width"], values["camera.height"]),
                "profile": "default",
                "revision": self.registry.revision,
                "metrics": dict(self.metrics),
                "stage_errors": dict(self.stage_errors),
                "last_error": self.last_error,
                "capabilities": dict(self.capabilities),
                "uptime_s": int(time.time() - self.started_at),
            }

    def set_control(self, action):
        with self.lock:
            if action == "start":
                self.running = True
            elif action == "pause":
                self.running = False
            elif action == "step":
                self.running = False
                self.step_requested = True
            elif action == "freeze":
                self.frozen = True
            elif action == "unfreeze":
                self.frozen = False
            else:
                raise ValueError("unknown control action: %s" % action)
            return self.running

    def is_frozen(self):
        with self.lock:
            return self.frozen

    def should_process(self):
        with self.lock:
            if self.running:
                return True
            if self.step_requested:
                self.step_requested = False
                return True
            return False

    def publish(self, frames, fps, metrics, stage_errors, capabilities=None, camera_fps=None):
        with self.lock:
            self.frames.update(frames)
            self.frame_sequence += 1
            self.fps = fps
            self.camera_fps = fps if camera_fps is None else camera_fps
            self.metrics = dict(metrics)
            self.stage_errors = dict(stage_errors)
            if capabilities is not None:
                self.capabilities = dict(capabilities)
            self.last_error = None

    def publish_error(self, exc):
        with self.lock:
            self.last_error = "%s: %s" % (type(exc).__name__, exc)

    def frame(self, name):
        with self.lock:
            return self.frames.get(name) or self.frames.get("processed") or self.frames.get("original")
