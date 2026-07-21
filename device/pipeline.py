"""Real MaixPy image pipeline. No OpenCV emulation is used."""

import time


STAGE_NAMES = ("roi", "resize", "grayscale", "mean", "gaussian", "median", "binary", "edge")


class PipelineResult:
    def __init__(self, original, processed, metrics, errors):
        self.original = original
        self.processed = processed
        self.metrics = metrics
        self.errors = errors


class VisionPipeline:
    def __init__(self, registry):
        self.registry = registry

    def process(self, frame):
        from maix import image

        work = frame
        metrics = {}
        errors = {}
        values = self.registry.values()

        work = self._stage("roi", metrics, errors, work, lambda img: self._roi(img, values))
        work = self._stage("resize", metrics, errors, work, lambda img: self._resize(img, values, image))
        work = self._stage("grayscale", metrics, errors, work, lambda img: self._grayscale(img, values, image))

        # ROI、resize 和 grayscale 都会返回新图。仅在它们全部未产生新图、
        # 且后面确实有原地算法时才复制，避免默认路径每帧复制 640×480 原图。
        mutates_in_place = any((
            values["mean.enabled"], values["gaussian.enabled"], values["median.enabled"],
            values["binary.enabled"], values["edge.enabled"],
        ))
        if mutates_in_place and work is frame:
            work = self._stage("copy", metrics, errors, work, lambda img: img.copy())
        work = self._stage("mean", metrics, errors, work, lambda img: self._mean(img, values))
        work = self._stage("gaussian", metrics, errors, work, lambda img: self._gaussian(img, values))
        work = self._stage("median", metrics, errors, work, lambda img: self._median(img, values))
        work = self._stage("binary", metrics, errors, work, lambda img: self._binary(img, values))
        work = self._stage("edge", metrics, errors, work, lambda img: self._edge(img, values, image))
        return PipelineResult(frame, work, metrics, errors)

    @staticmethod
    def _stage(name, metrics, errors, image_value, operation):
        started = time.time()
        try:
            result = operation(image_value)
            return image_value if result is None else result
        except Exception as exc:
            errors[name] = "%s: %s" % (type(exc).__name__, exc)
            return image_value
        finally:
            metrics[name] = (time.time() - started) * 1000.0

    @staticmethod
    def _roi(img, values):
        if not values["roi.enabled"]:
            return img
        return img.crop(*values["roi.rect"])

    @staticmethod
    def _resize(img, values, image_module):
        if not values["resize.enabled"]:
            return img
        method_name = "FIT_NEAREST" if values["resize.method"] == "nearest" else "FIT_BILINEAR"
        method = getattr(image_module.ResizeMethod, method_name, None)
        if method is None:
            return img.resize(values["resize.width"], values["resize.height"])
        return img.resize(values["resize.width"], values["resize.height"], method=method)

    @staticmethod
    def _grayscale(img, values, image_module):
        if not values["grayscale.enabled"]:
            return img
        return img.to_format(image_module.Format.FMT_GRAYSCALE)

    @staticmethod
    def _mean(img, values):
        if values["mean.enabled"]:
            img.mean(values["mean.size"])
        return img

    @staticmethod
    def _gaussian(img, values):
        if values["gaussian.enabled"]:
            img.gaussian(values["gaussian.size"], unsharp=values["gaussian.unsharp"],
                         mul=values["gaussian.mul"], add=values["gaussian.add"])
        return img

    @staticmethod
    def _median(img, values):
        if values["median.enabled"]:
            img.median(values["median.size"], percentile=values["median.percentile"])
        return img

    @staticmethod
    def _binary(img, values):
        if values["binary.enabled"]:
            img.binary([values["binary.gray_range"]], invert=values["binary.invert"])
        return img

    @staticmethod
    def _edge(img, values, image_module):
        if not values["edge.enabled"]:
            return img
        edge_type = (image_module.EdgeDetector.EDGE_CANNY
                     if values["edge.type"] == "canny"
                     else image_module.EdgeDetector.EDGE_SIMPLE)
        img.find_edges(edge_type, threshold=values["edge.canny_range"])
        return img
