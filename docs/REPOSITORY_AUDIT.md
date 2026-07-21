# 最近视觉项目审计与 MVP 决策

审计时间：2026-07-21。当前工作目录在开始时为空，因此本项目以独立目录创建，没有修改以下旧仓库。

## 读取的项目

### `superiwan/2023_E`

重点读取：

- `maixvision_projects/red_target/config.py`
- `maixvision_projects/red_target/main.py`
- `maixvision_projects/red_target/rectangle_lock.py`

现有现场参数包括：

- 相机：`640×480`、30 FPS、1 buffer；
- 矩形算法图：`320×240`、每 2 帧检测；
- `RECT_THRESHOLD = 10000`；
- 最小矩形面积比 `0.05`；
- A4 期望宽高比 `1.414`，容差 `0.25`；
- 内外框最小面积比 `0.50`；
- 角点最大抖动 `5 px`、面积最大变化率 `0.10`；
- 稳定帧 `3`、双框丢失容忍 `15`；
- 红色 LAB `[[0, 80, 40, 80, 10, 80]]`；
- 激光像素数 `2..500`、最大跳变 `100 px`。

这些参数会在阶段 2 进入 schema，并沿用“底层候选 + 项目二次过滤”的分层，不把 Python 过滤错误描述成降低了 `find_rects()` 的扫描成本。

### `superiwan/2021_F`

当前 MaixCAM Pro 工程使用 `nn.YOLOv8(..., dual_buff=True)`，并区分 AI FPS 与 UI FPS。这个做法被本调参器吸收为“处理 FPS、相机 FPS、JPEG/阶段耗时分别展示”。旧 K210/OpenMV 阈值只作为历史参考，不直接当作 MaixPy4 默认值。

### `superiwan/2022_Cvision`

Apriltag 测距项目已经采用 `640×480` 原图和 `160×120` 检测图，并把角点映射回原图。这验证了“预览坐标与算法坐标分离”是用户现有项目中的稳定模式。

### `superiwan/2026-School-Competition`

纸牌项目使用置信度阈值、ROI、最小宽高、滑动投票和平均置信度过滤。后续通用检测器 adapter 应同时暴露单帧阈值与跨帧判定，不把两者混成一个“置信度”。

### `superiwan/maixcam`

该旧工程将 Maix 图像转为 OpenCV/Numpy，使用 `cv2.threshold/findContours/approxPolyDP`。这条路径不进入本调参器：当前目标是得到与部署项目一致的 MaixPy `image.*` 算法结果，并避免依赖 `cv2` 在所有 MaixPy 固件都可用。

## 当前官方 API 清单

基于 2026-07-21 读取的 MaixPy 官方 API 页面与 `sipeed/MaixPy` 官方示例：

- `camera.Camera(width, height, format, fps, buff_num)`；
- `set_resolution()`、`set_fps()`、`hmirror()`、`vflip()`；
- `exp_mode(AeMode)`、`exposure()`、`gain()`、`luma()`、`constrast()`、`saturation()`；
- `awb_mode()`、`set_awb()`、`set_wb_gain()`；
- `Image.crop()`、`resize()`、`to_format()`；
- `mean()`、`median()`、`gaussian()`；
- `binary()`、`find_edges()`、`find_rects()`、`find_blobs()`；
- `to_jpeg()`、`to_bytes()`。

官方 `maix.http.Server` 当前公开接口主要是 `set_html()` 与 `write(img)` 的单页图像流模式，不能直接覆盖本项目需要的多 JSON 路由。因此 MVP 使用标准库 `ThreadingHTTPServer`，并把它列为首轮真机兼容性验证项。

## 推荐架构

```text
browser controls
      │ PATCH /api/parameters
      ▼
ParameterRegistry ─── atomic validation / revision
      │
      ▼
CameraManager → VisionPipeline → PreviewEncoder
      │                 │                │
      └── capability    └── stage error  └── JPEG + timing
                 \          │          /
                    TunerState
                        │
                        ▼
                 HTTP polling API
```

设备图像对象只在相机主循环中处理。HTTP 线程只读取不可变的 JPEG bytes 和字典快照，避免浏览器请求与 Maix 图像对象并发访问。

## MVP 兼容风险

1. MaixCAM Pro 不同固件可能裁剪 `http.server`；需在真机验证导入和多线程稳定性。
2. 不同传感器支持的曝光、增益、亮度、白平衡范围不同；当前封装会做能力探测，但范围仍需在目标板校准。
3. 当前 MaixPy 对比度 API 拼写是 `constrast()`，未来若修正，需要兼容两个名称。
4. `find_rects()` 在 `640×480` 已复现 fast frame buffer 溢出，阶段 2 必须默认在 `320×240` 或 ROI 上运行。
5. 同时编码原图和处理图会增加耗时；需要在真机测量帧间隔分布，而不只看平均 FPS。
6. 单阶段异常继续下一阶段时，图像格式可能不符合后续阶段预期；浏览器必须显示最先发生的阶段错误，不能只给空白画面。

