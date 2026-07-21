"""Schema-driven runtime parameters with strict, atomic validation."""

from copy import deepcopy


class ParameterError(ValueError):
    """Raised when a parameter update cannot be accepted."""


def _parameter(key, label, group, kind, default, **metadata):
    item = {
        "key": key,
        "label": label,
        "group": group,
        "type": kind,
        "default": default,
        "description": metadata.pop("description", ""),
        "requires_restart": metadata.pop("requires_restart", False),
    }
    item.update(metadata)
    return item


PARAMETERS = [
    _parameter("camera.width", "采集宽度", "相机 / ISP", "int", 320, min=160, max=1920, step=16,
               requires_restart=True, description="作用：决定每帧横向像素数。当前项目固定用 320；修改后需重启应用。"),
    _parameter("camera.height", "采集高度", "相机 / ISP", "int", 240, min=120, max=1080, step=8,
               requires_restart=True, description="作用：决定每帧纵向像素数。当前项目固定用 240；修改后需重启应用。"),
    _parameter("camera.fps", "目标 FPS", "相机 / ISP", "int", 30, min=5, max=60, step=1,
               requires_restart=True, description="作用：设置摄像头期望采集速度。算法较慢时，实际 FPS 会低于这个数。"),
    _parameter("camera.buffer_count", "缓冲帧数", "相机 / ISP", "int", 1, min=1, max=4, step=1,
               requires_restart=True, description="作用：缓存更多相机帧可减少断流，但会增加画面延迟；调参建议保持 1。"),
    _parameter("camera.hmirror", "水平镜像", "相机 / ISP", "bool", False,
               description="作用：把画面左右翻转。摄像头安装方向与实际左右相反时开启。"),
    _parameter("camera.vflip", "垂直翻转", "相机 / ISP", "bool", False,
               description="作用：把画面上下翻转。摄像头倒装时开启。"),
    _parameter("camera.auto_exposure", "自动曝光", "相机 / ISP", "bool", True,
               description="作用：让相机自动维持亮度。现场光线固定、阈值需长期稳定时，可关闭后手动设曝光。"),
    _parameter("camera.exposure", "曝光时间", "相机 / ISP", "int", 2500, min=1, max=1000000, step=100,
               visible_when={"camera.auto_exposure": False},
               description="作用：控制传感器受光时间。数值越大越亮，但运动拖影也越明显。"),
    _parameter("camera.gain", "模拟增益", "相机 / ISP", "int", 0, min=0, max=100, step=1,
               visible_when={"camera.auto_exposure": False},
               description="作用：放大传感器信号。数值越大越亮，但噪点也会增多。"),
    _parameter("camera.luma", "亮度", "相机 / ISP", "int", 50, min=0, max=100, step=1,
               description="作用：整体提亮或压暗 ISP 输出，会直接改变二值化和 Canny 的输入。"),
    _parameter("camera.contrast", "对比度", "相机 / ISP", "int", 50, min=0, max=100, step=1,
               description="作用：拉大明暗差异。提高后轮廓更明显，但暗部和亮部细节可能丢失。"),
    _parameter("camera.saturation", "饱和度", "相机 / ISP", "int", 50, min=0, max=100, step=1,
               description="作用：调整颜色鲜艳程度。当前灰度/Canny 流水线受它影响较小。"),

    _parameter("roi.enabled", "启用 ROI", "01 · 处理区域", "bool", False,
               description="作用：只处理指定矩形区域，可忽略无关背景并减少计算量。"),
    _parameter("roi.rect", "处理区域", "01 · 处理区域", "roi", [0, 0, 320, 240],
               visible_when={"roi.enabled": True},
               description="作用：用 X、Y、宽度 W、高度 H 定义处理框；坐标原点在画面左上角。"),

    _parameter("resize.enabled", "启用缩放", "02 · 尺寸转换", "bool", False,
               description="作用：在算法前再次改变图像尺寸。当前已直接采集 320×240，通常不需要开启。"),
    _parameter("resize.width", "算法宽度", "02 · 尺寸转换", "int", 320, min=80, max=1280, step=8,
               visible_when={"resize.enabled": True},
               description="作用：设置缩放后的宽度。越小通常越快，但小目标和细边缘更容易丢失。"),
    _parameter("resize.height", "算法高度", "02 · 尺寸转换", "int", 240, min=60, max=720, step=8,
               visible_when={"resize.enabled": True},
               description="作用：设置缩放后的高度。应与宽度保持合适比例，避免目标被拉伸。"),
    _parameter("resize.method", "缩放算法", "02 · 尺寸转换", "select", "bilinear",
               options=[{"value": "nearest", "label": "Nearest"},
                        {"value": "bilinear", "label": "Bilinear"}],
               visible_when={"resize.enabled": True},
               description="作用：Nearest 更快但边缘锯齿明显；Bilinear 更平滑但稍慢。"),

    _parameter("grayscale.enabled", "转灰度", "03 · 灰度", "bool", True,
               description="作用：把彩色图转换为单通道明暗图；二值化和 Canny 通常需要开启。"),

    _parameter("mean.enabled", "启用均值滤波", "04 · 降噪", "bool", False,
               description="作用：用邻域平均值平滑噪点；速度较快，但会让细边缘变模糊。"),
    _parameter("mean.size", "均值核半径", "04 · 降噪", "int", 1, min=0, max=4, step=1,
               visible_when={"mean.enabled": True},
               description="作用：控制均值滤波范围。数值越大，平滑越强、速度越慢、细节越少。"),
    _parameter("gaussian.enabled", "启用高斯滤波", "04 · 降噪", "bool", False,
               description="作用：抑制随机噪声，让 Canny 边缘更稳定；MaixCAM 上开销较大。"),
    _parameter("gaussian.size", "高斯核半径", "04 · 降噪", "int", 1, min=0, max=4, step=1,
               visible_when={"gaussian.enabled": True},
               description="作用：控制高斯核大小；1 对应 3×3，2 对应 5×5，越大越平滑也越慢。"),
    _parameter("gaussian.unsharp", "反锐化", "04 · 降噪", "bool", False,
               visible_when={"gaussian.enabled": True},
               description="作用：切换为 Unsharp 锐化效果，强调细节和边缘，也可能放大噪点。"),
    _parameter("gaussian.mul", "乘数 mul", "04 · 降噪", "float", -1.0, min=-1.0, max=4.0, step=0.05,
               visible_when={"gaussian.enabled": True},
               description="作用：高级输出倍率。-1 使用算法默认值；不清楚效果时保持默认。"),
    _parameter("gaussian.add", "偏移 add", "04 · 降噪", "float", 0.0, min=-255.0, max=255.0, step=1.0,
               visible_when={"gaussian.enabled": True},
               description="作用：给滤波结果统一增加或减去亮度；通常保持 0。"),
    _parameter("median.enabled", "启用中值滤波", "04 · 降噪", "bool", False,
               description="作用：去除盐胡椒状亮点/黑点，较能保留边缘，但计算开销较大。"),
    _parameter("median.size", "中值核半径", "04 · 降噪", "int", 1, min=0, max=4, step=1,
               visible_when={"median.enabled": True},
               description="作用：控制中值滤波邻域。越大去噪越强，但小目标更容易被抹掉。"),
    _parameter("median.percentile", "中值百分位", "04 · 降噪", "float", 0.5, min=0.0, max=1.0, step=0.05,
               visible_when={"median.enabled": True},
               description="作用：0.5 是标准中值；偏低保留暗像素，偏高保留亮像素。"),

    _parameter("binary.enabled", "启用二值化", "05 · 二值化", "bool", False,
               description="作用：把指定灰度范围变成白色，其余变成黑色，方便分离目标和背景。"),
    _parameter("binary.gray_range", "灰度范围", "05 · 二值化", "int_range", [0, 128], min=0, max=255, step=1,
               visible_when={"binary.enabled": True},
               description="作用：MIN 到 MAX 之间的像素会被选中。先调 MIN 去噪，再调 MAX 保留目标。"),
    _parameter("binary.invert", "反色", "05 · 二值化", "bool", False,
               visible_when={"binary.enabled": True},
               description="作用：交换黑白结果。目标显示成黑色而背景为白色时开启。"),

    _parameter("edge.enabled", "启用边缘检测", "06 · 边缘检测", "bool", True,
               description="作用：只保留明暗变化明显的轮廓线，适合找直线、矩形和外形。"),
    _parameter("edge.type", "边缘算法", "06 · 边缘检测", "select", "canny",
               options=[{"value": "canny", "label": "Canny"},
                        {"value": "simple", "label": "Simple"}],
               visible_when={"edge.enabled": True},
               description="作用：Canny 轮廓更完整但较慢；Simple 更快，但没有双阈值控制。"),
    _parameter("edge.canny_range", "Canny 阈值", "06 · 边缘检测", "int_range", [70, 160], min=0, max=255, step=1,
               visible_when={"edge.enabled": True},
               description="作用：MIN 决定弱边缘灵敏度，MAX 决定强边缘门槛；数值越低，检测到的线越多。"),

    _parameter("preview.quality", "JPEG 质量", "预览传输", "int", 65, min=25, max=95, step=1,
               description="作用：只影响电脑浏览器画质和编码耗时，不改变视觉算法结果。"),
    _parameter("preview.every_n_frames", "每 N 帧编码", "预览传输", "int", 2, min=1, max=15, step=1,
               description="作用：每隔多少算法帧更新一次浏览器画面。越大越省编码，但预览跳动更明显。"),
]


class ParameterRegistry:
    def __init__(self, schema=None, initial=None):
        self._schema = deepcopy(schema or PARAMETERS)
        self._definitions = {item["key"]: item for item in self._schema}
        self._values = {item["key"]: deepcopy(item["default"]) for item in self._schema}
        self.revision = 0
        if initial:
            self.update(initial)

    def schema(self):
        result = deepcopy(self._schema)
        for item in result:
            item["current_value"] = deepcopy(self._values[item["key"]])
        return result

    def values(self):
        return deepcopy(self._values)

    def get(self, key, default=None):
        return self._values.get(key, default)

    def reset(self):
        self._values = {item["key"]: deepcopy(item["default"]) for item in self._schema}
        self.revision += 1
        return self.values()

    def update(self, changes):
        if not isinstance(changes, dict) or not changes:
            raise ParameterError("values must be a non-empty object")
        candidate = self.values()
        for key, value in changes.items():
            definition = self._definitions.get(key)
            if definition is None:
                raise ParameterError("unknown parameter: %s" % key)
            candidate[key] = self._validate(definition, value)
        self._validate_relations(candidate)
        self._values = candidate
        self.revision += 1
        return self.values()

    def _validate(self, definition, value):
        kind = definition["type"]
        if kind == "bool":
            if type(value) is not bool:
                raise ParameterError("%s must be bool" % definition["key"])
            return value
        if kind == "int":
            if type(value) is not int:
                raise ParameterError("%s must be int" % definition["key"])
            return self._bounded(definition, value)
        if kind == "float":
            if type(value) not in (int, float):
                raise ParameterError("%s must be a number" % definition["key"])
            return float(self._bounded(definition, float(value)))
        if kind == "select":
            allowed = [option["value"] for option in definition.get("options", [])]
            if value not in allowed:
                raise ParameterError("%s must be one of %s" % (definition["key"], allowed))
            return value
        if kind == "int_range":
            if not isinstance(value, list) or len(value) != 2 or any(type(item) is not int for item in value):
                raise ParameterError("%s must contain two integers" % definition["key"])
            result = [self._bounded(definition, item) for item in value]
            if result[0] > result[1]:
                raise ParameterError("%s minimum must not exceed maximum" % definition["key"])
            return result
        if kind == "roi":
            if not isinstance(value, list) or len(value) != 4 or any(type(item) is not int for item in value):
                raise ParameterError("%s must be [x, y, width, height]" % definition["key"])
            if min(value) < 0 or value[2] < 1 or value[3] < 1:
                raise ParameterError("%s contains an invalid rectangle" % definition["key"])
            return list(value)
        raise ParameterError("unsupported parameter type: %s" % kind)

    @staticmethod
    def _bounded(definition, value):
        if "min" in definition and value < definition["min"]:
            raise ParameterError("%s is below %s" % (definition["key"], definition["min"]))
        if "max" in definition and value > definition["max"]:
            raise ParameterError("%s is above %s" % (definition["key"], definition["max"]))
        return value

    @staticmethod
    def _validate_relations(values):
        x, y, width, height = values["roi.rect"]
        if values["roi.enabled"] and (
            x + width > values["camera.width"] or y + height > values["camera.height"]
        ):
            raise ParameterError("ROI must stay inside the camera frame")
