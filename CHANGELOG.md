# Changelog

## v1.2.5

- 固件页新增独立更新检查。按运行设备版本比较 GitHub 正式版，支持按 PCB 板号单独下载、校验及缓存镜像，保留 BOOT 设备选择与烧录确认。
- 新增独立的 versions.json 和两个 BIN 发布附件。v1.0.2 和 v1.2.3 固件内容与上次发布相同，无需重复烧录。

## v1.2.4

- 硬件 v1.0 对应固件 v1.0.2，硬件 v1.2 对应固件 v1.2.3。新增经典 CAN 扩展帧与远程帧发送，支持单发、软件周期、硬件周期、只读监测、SDK、ROS 2 和 vcan。
- Windows 上位机新增 GitHub 检查更新和校验升级。烧录已知镜像前要求确认 PCB 板号。
- 修复标准帧长度不匹配、USB 帧头重叠、监测 TX 计数和发送回执超时处理。[测试范围](docs/can-classic.md)

## v1.2.3 (2026-12-28)
- **固件**：发布 `v1.2.2`（v1.2 硬件，USB `0122`）与 `v1.0.1`（v1.0 硬件，USB `010e`），新增 USBFS 接口 1 只读监测流（`0x90/91/95/96/98`），支持在 SDK 控制总线时并行开启只读 GUI 监测；v1.2 同步包含 Type-C 声明状态查询（`0x0F/0x8F`）。
- **上位机与 SDK**：`Xhub-tool-v1.2.3.exe` 重构为 Xshared 分层结构（`software/gui/` + `software/sdk/` + `software/ros2/` + 顶层 `tests/`），对齐 `PySide6 + PySide6-Fluent-Widgets + pyqtgraph` 技术栈，新增实时速率曲线与只读监测转发（`xhub_tap.py` / `xhub_pipe.py`），向下兼容 v1.0.x 硬件。
- **发布与文档**：重写首页 README 为“拿到硬件 3 分钟上手”中文指南，更新界面预览图 `media/monitor.png`，提供 Windows 免安装发布包（含上位机 EXE、`wchisp.exe`、v1.0/v1.2 双版固件与校验清单）。
- **仓库规范化**：按 Xshared V1.0 规范将大体积芯片手册 PDF 与历史 `s19/*.csv.gz` 迁出 Git 至 `.local/`，清理空目录，仓库跟踪体积降至 ~11 MB。

## V1.0 · S20-dev1 (2026-12-20)
- 集成单芯片 `CH32V307RCT6` 固件（USBHS CMSIS-DAP + USBFS 主控 CAN/RS485）、单标准 ID CAN 硬件周期发送。
- 集成 PySide6 上位机与 Python SDK（`software/sdk/`），含 ROS 2 直连与离线单测。
- 完成 1 kHz CAN 硬件周期 + 4 Mbps RS485 并发台架测试（主机测得 CAN 周期间隔绝对误差 P99 为 85 µs）。

## V1.0 · RC2 / S0
- 建立 Windows 可复现离线构建基线（`scripts/baseline.py`）与 WCH ISP 预检守卫（`scripts/isp.py`）。
