# Changelog

## Unreleased
- 按 Xshared 标准目录规范重组仓库：`firmware/`（原 `Xhub/`）、`software/`（原 `Xhub-tool/`）、`hardware/`（开源硬件结构：`lceda/`、`schematic/`、`pcb/`、`bom/`）、`scripts/stages/`（原 `scripts/s1..s20`）、`docs/datasheets/` 与 `docs/archive/`。
- 移除仓库内嵌的 `.agents/`、`.tools/`、`jlcmcp` 子模块及早期 AI EDA 过程缓存，工具与 Skill 统一由工作站集中管理。
- 将本机历史大体积 `.exe`/`.bin` 构建产物与临时日志迁出至 `.local/`（gitignore）。
- 补齐开源协议 `LICENSE`、`media/` 展示目录与 `hardware/datasheets.md` 索引。

## V1.0 · S20-dev1 (2026-12-20)
- 集成单芯片 `CH32V307RCT6` 固件（USBHS CMSIS-DAP + USBFS 主控 CAN/RS485）、单标准 ID CAN 硬件周期发送。
- 集成 PySide6 上位机与 Python SDK（`software/sdk/`），含 ROS 2 直连与离线单测。
- 完成 1 kHz CAN 硬件周期 + 4 Mbps RS485 并发台架测试（主机测得 CAN 周期间隔绝对误差 P99 为 85 µs）。

## V1.0 · RC2 / S0
- 建立 Windows 可复现离线构建基线（`scripts/baseline.py`）与 WCH ISP 预检守卫（`scripts/isp.py`）。
