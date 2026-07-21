# MaixCAM Pro 实时视觉流水线调参器

这是一个独立的“MaixCAM 设备端 + PC 浏览器前端”调参工具。图像处理实际运行在 MaixCAM Pro 的 MaixPy 上，浏览器只负责显示、修改运行时参数和导出配置；项目不会使用 PC OpenCV 模拟 MaixPy 的处理结果。

当前版本为 `0.3.0`，完成了阶段 1 的可运行闭环，并提前提供了配置导出骨架：

- `camera → ROI → resize → grayscale → mean / gaussian / median → binary → edge` 可开关流水线；
- 参数 schema 自动生成前端控件，参数修改经校验后作用于下一帧；
- 原图与当前阶段图双预览；
- 一键定格真实画面，定格后修改参数只重算同一帧；
- 新手调节顺序引导、二值/Canny 快捷模式和性能档位；
- 白色仪器工作台主题，全部参数均显示用途和调节影响；
- 各阶段耗时移入右侧可折叠“性能监控”，不再遮挡图像；
- 开始、暂停、单帧、恢复默认、撤销和重做；
- 各阶段耗时、JPEG 编码耗时、总耗时和 FPS；
- 单阶段异常隔离，错误会返回浏览器，不会直接中断整个主循环；
- 导出 `vision_config.py`、JSON profile 和 ZIP；
- 不依赖前端框架，也不引入设备端第三方 Python 包；
- `--mock` 仅用于本地开发 UI/API，并明确标注它不是 MaixPy 算法结果。

## 文件结构

```text
.
├─ main.py                         # MaixVision 项目入口
├─ app.yaml                        # MaixPy 应用打包信息
├─ device/
│  ├─ main.py                      # 启动与生命周期
│  ├─ camera_manager.py            # Camera API 兼容封装
│  ├─ parameter_registry.py        # schema、默认值和原子校验
│  ├─ pipeline.py                  # 真实 MaixPy 图像流水线
│  ├─ preview_encoder.py           # JPEG 编码与耗时
│  ├─ state.py                     # 相机线程与 HTTP 线程共享状态
│  ├─ server.py                    # 静态文件和 JSON API
│  └─ config_exporter.py           # JSON / Python / ZIP 导出
├─ web/
│  ├─ index.html
│  ├─ app.js
│  └─ style.css
├─ profiles/default.json
├─ docs/REPOSITORY_AUDIT.md
└─ tests/
```

## 在 PC 上预览界面

PC 模式不导入 `maix`，适合在上板前验证参数面板和接口：

```powershell
py -3.12 -m device.main --mock --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000`。

Mock 画面只用于确认界面与热更新链路。它不会用 OpenCV 重现 Gaussian、Binary 或 Canny，因此不能拿来判断现场阈值效果。

## 最简单的使用方法

当前真机地址为 `http://192.168.1.9:8000`。直接双击项目根目录的 `打开调参器.cmd`，脚本会依次尝试当前 Wi-Fi 地址、mDNS 和常见 USB 网卡地址，找到设备后自动打开浏览器。

进入页面后按黄色引导操作：

1. 对准要识别的目标；
2. 点右上角“定格画面”；
3. 选择“调二值”或“调 Canny”；
4. 先粗调阈值 `MIN` 去掉背景噪声；
5. 再微调 `MAX` 保留目标轮廓；
6. 导出配置。

设备端安装完成后，`vision_tuner` 会写入 MaixPy 官方的 `/maixapp/auto_start.txt`。开机时会自动运行；MaixVision 连接设备时仍能按官方流程停止该应用并释放摄像头。

## 在 MaixCAM Pro 上开发运行

1. 在 MaixVision 中打开本项目目录，而不是只打开 `main.py`。
2. 选择“运行项目”，保证 `device/`、`web/`、`profiles/` 与入口一起上传。
3. 让 PC 与 MaixCAM 位于同一网络，或使用设备提供的 USB 网络。
4. 观察 MaixVision 终端打印的地址。默认监听端口为 `8000`。
5. 在 PC 浏览器打开 `http://<MaixCAM-IP>:8000`。

USB 网络常见地址可能是 `10.123.136.1` 或 `10.123.137.1`，应以当前设备实际网络信息为准。

如果要作为应用安装：

```powershell
maixtool release
```

也可以在项目根目录运行 `maixtool deploy`，再由设备扫码安装。以上流程来自当前 MaixPy 应用文档；首次部署仍建议先在 MaixVision 中运行并看板端日志。

## HTTP API

| 方法 | 地址 | 说明 |
| --- | --- | --- |
| `GET` | `/api/schema` | 参数 schema 与当前值 |
| `GET` | `/api/state` | FPS、耗时、错误、能力检测 |
| `GET` | `/api/frame?view=original` | 原始 JPEG |
| `GET` | `/api/frame?view=processed` | 当前流水线 JPEG |
| `PATCH` | `/api/parameters` | 原子更新 `{ "values": { ... } }` |
| `POST` | `/api/control` | `start`、`pause`、`step`、`freeze` 或 `unfreeze` |
| `POST` | `/api/reset` | 恢复默认值 |
| `GET` | `/api/profile` | 下载当前 JSON profile |
| `GET` | `/api/export/config.py` | 生成 Python 常量配置 |
| `GET` | `/api/export/profile.zip` | 导出 profile 包 |

示例：

```powershell
Invoke-RestMethod -Method Patch `
  -Uri http://10.123.136.1:8000/api/parameters `
  -ContentType application/json `
  -Body '{"values":{"edge.canny_range":[65,150]}}'
```

参数更新是原子的：只要其中一个键未知、类型错误、超出范围或破坏参数关系，整次更新都会被拒绝。

## 当前设备 API 使用

本版本只调用已经由当前 MaixPy 官方 API 或官方示例确认的接口：

- 相机：`camera.Camera(...)`、`read()`、`hmirror()`、`vflip()`、`exp_mode()`、`exposure()`、`gain()`、`luma()`、`constrast()`、`saturation()`；
- 图像：`copy()`、`crop()`、`resize()`、`to_format(FMT_GRAYSCALE)`、`mean()`、`gaussian()`、`median()`、`binary()`、`find_edges()`、`to_jpeg()`、`to_bytes()`；
- 生命周期：`app.need_exit()`。

MaixPy 当前公开的对比度方法名确实是 `constrast()`（历史拼写），设备封装中保留了这个名字。相机能力因传感器与固件而异，不能设置的动态控制会记录为 `false`，不会让视觉主循环退出。

## 性能与内存边界

- 按当前项目要求，摄像头直接采集并处理 `320×240`，默认不再做 `640×480 → 320×240` resize。
- 真机实测默认“平衡”配置关闭高斯、JPEG 质量 65；需要更平滑的边缘时可点“精度”档重新启用高斯。
- 当前每 2 帧编码一次处理图，原图参照低频编码；浏览器只在设备产生新帧后取图。
- 定格时原图 JPEG 只编码一次，参数 revision 未变化时设备不会重复执行流水线。
- 前端断开不会停止设备主循环；HTTP handler 只读取最近一次发布的 JPEG。
- 不通过降低分辨率、提高阈值或跳过检测来偷偷换 FPS。任何精度/性能取舍都应作为显式参数在真机上 A/B。

## 测试

本地测试不要求安装 MaixPy：

```powershell
py -3.12 -m unittest discover -s tests -v
py -3.12 -m compileall -q device tests main.py
```

这些测试覆盖参数边界、原子回滚、关系校验、配置导出和 HTTP 热更新。图像算法的真实像素结果只能在 MaixCAM Pro 上验证。

## 已知限制与后续阶段

当前尚未宣称完成的能力：

- 阶段 2：`find_rects()`、红色激光 `find_blobs()`、候选淘汰原因和跨帧稳定器；
- 阶段 3：命名 profile 的设备端持久保存/加载、对 `red_target/config.py` 的带备份定向应用；
- 阶段 4：画面框选 ROI、点击取色、LAB 百分位建议、录制与回放（单帧定格已提前完成）；
- 阶段 5：单参数扫描和 A/B 对比；
- 自动曝光稳定 2 秒后锁定、白平衡增益目前只有 schema 设计位，尚未上板验证，因此没有在 UI 中伪装成可用功能。

另外，自定义 JSON API 使用 Python 标准库 `http.server`。MaixCAM Pro 的系统 Python 通常具备该模块，但不同固件裁剪情况可能不同；首次上板需要验证。如果固件缺失该模块，应改成原始 `socket` 路由层，而不是退回 PC 图像处理。
