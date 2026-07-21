"""Real-device and local mock runtime loops."""

import html
import time

from .camera_manager import CameraManager
from .pipeline import VisionPipeline
from .preview_encoder import encode_jpeg


class RealRuntime:
    def __init__(self, state):
        self.state = state
        self.camera = CameraManager(state.registry)
        self.pipeline = VisionPipeline(state.registry)
        self.last_frame_time = time.time()
        self.fps = 0.0
        self.frame_index = 0
        self.frozen_frame = None
        self.frozen_original = None
        self.frozen_quality = None
        self.frozen_revision = -1
        self.original_frame_index = 0

    def tick(self):
        if self.state.is_frozen():
            self._tick_frozen()
            return
        self._release_frozen()
        if not self.state.should_process():
            time.sleep(0.03)
            return
        started = time.time()
        frame = self.camera.read()
        result = self.pipeline.process(frame)
        now = time.time()
        delta = max(0.000001, now - self.last_frame_time)
        self.last_frame_time = now
        instantaneous = 1.0 / delta
        self.fps = instantaneous if not self.fps else self.fps * 0.8 + instantaneous * 0.2
        self.frame_index += 1

        frames = {}
        metrics = dict(result.metrics)
        every_n = self.state.registry.get("preview.every_n_frames")
        if self.frame_index % every_n == 0:
            quality = self.state.registry.get("preview.quality")
            processed, processed_ms = encode_jpeg(result.processed, quality)
            frames = {"processed": processed, "result": processed}
            metrics["jpeg"] = processed_ms

            # 原图用于参照，不必和算法输出同频编码。首帧立即给出，之后低频刷新。
            original_every = max(8, every_n * 4)
            if self.original_frame_index == 0 or self.frame_index % original_every == 0:
                original, original_ms = encode_jpeg(result.original, quality)
                frames["original"] = original
                metrics["jpeg"] += original_ms
                self.original_frame_index += 1
        metrics["total"] = (time.time() - started) * 1000.0
        self.state.publish(frames, self.fps, metrics, result.errors, self.camera.capabilities)

    def _tick_frozen(self):
        revision = self.state.registry.revision
        if self.frozen_frame is not None and revision == self.frozen_revision:
            time.sleep(0.03)
            return

        started = time.time()
        if self.frozen_frame is None:
            # 定格时只复制一次原始帧，之后所有参数都在这一帧上重复处理。
            self.frozen_frame = self.camera.read().copy()
            self.frozen_original = None
            self.frozen_quality = None

        result = self.pipeline.process(self.frozen_frame)
        quality = self.state.registry.get("preview.quality")
        processed, processed_ms = encode_jpeg(result.processed, quality)
        frames = {"processed": processed, "result": processed}
        jpeg_ms = processed_ms
        if self.frozen_original is None or self.frozen_quality != quality:
            self.frozen_original, original_ms = encode_jpeg(self.frozen_frame, quality)
            self.frozen_quality = quality
            jpeg_ms += original_ms
        frames["original"] = self.frozen_original

        metrics = dict(result.metrics)
        metrics["jpeg"] = jpeg_ms
        metrics["total"] = (time.time() - started) * 1000.0
        self.frozen_revision = revision
        self.state.publish(frames, 0.0, metrics, result.errors, self.camera.capabilities, camera_fps=0.0)

    def _release_frozen(self):
        if self.frozen_frame is None:
            return
        self.frozen_frame = None
        self.frozen_original = None
        self.frozen_quality = None
        self.frozen_revision = -1
        self.last_frame_time = time.time()

    def close(self):
        self.camera.close()


class MockRuntime:
    """Local UI/API development mode; it never claims to emulate MaixPy pixels."""

    def __init__(self, state):
        self.state = state
        self.started = time.time()
        self.frozen_revision = -1

    def tick(self):
        if self.state.is_frozen() and self.frozen_revision == self.state.registry.revision:
            time.sleep(0.03)
            return
        if not self.state.should_process():
            time.sleep(0.03)
            return
        values = self.state.registry.values()
        elapsed = time.time() - self.started
        metrics = {
            "roi": 0.12 if values["roi.enabled"] else 0.0,
            "resize": 0.82 if values["resize.enabled"] else 0.0,
            "grayscale": 0.44 if values["grayscale.enabled"] else 0.0,
            "gaussian": 1.38 if values["gaussian.enabled"] else 0.0,
            "binary": 0.31 if values["binary.enabled"] else 0.0,
            "edge": 2.46 if values["edge.enabled"] else 0.0,
            "jpeg": 3.16,
            "total": 9.74,
        }
        original = self._svg(values, elapsed, processed=False)
        processed = self._svg(values, elapsed, processed=True)
        self.state.publish({"original": original, "processed": processed, "result": processed},
                           0.0 if self.state.is_frozen() else 28.6, metrics, {}, {"mock": True},
                           camera_fps=0.0 if self.state.is_frozen() else 28.6)
        self.frozen_revision = self.state.registry.revision if self.state.is_frozen() else -1
        time.sleep(0.08)

    @staticmethod
    def _svg(values, elapsed, processed):
        label = "PIPELINE OUTPUT" if processed else "SENSOR INPUT"
        threshold = values["edge.canny_range"]
        scan = 40 + int(elapsed * 46) % 360
        color = "#42d3ff" if processed else "#ffc857"
        lines = []
        for index in range(8):
            x = 92 + index * 53
            height = 52 + (index * 31) % 135
            lines.append('<rect x="%s" y="%s" width="34" height="%s" rx="2" />' % (x, 305-height, height))
        svg = '''<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400" viewBox="0 0 640 400">
<rect width="640" height="400" fill="#0b0e11"/>
<g stroke="#25313a" stroke-width="1" opacity=".7">%s</g>
<g fill="none" stroke="%s" stroke-width="2" opacity=".9"><rect x="74" y="58" width="474" height="248" rx="8"/><path d="M74 178h474M311 58v248"/></g>
<g fill="%s" opacity=".3">%s</g>
<path d="M%s 42v302" stroke="%s" opacity=".45"/>
<text x="28" y="34" fill="%s" font-family="Consolas,monospace" font-size="15">%s</text>
<text x="28" y="374" fill="#90a2af" font-family="Consolas,monospace" font-size="13">CANNY %s—%s · MOCK FRAME (not MaixPy pixels)</text>
</svg>''' % ("".join('<path d="M0 %sH640M%s 0V400"/>' % (y, x) for y, x in zip(range(50, 400, 50), range(80, 640, 80))),
              color, color, "".join(lines), scan, color, color, html.escape(label), threshold[0], threshold[1])
        return svg.encode("utf-8")

    def close(self):
        pass
