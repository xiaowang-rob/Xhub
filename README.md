# XHub · Xshared（X分享站）开源硬件与通信工具

USB 2.0 四口 Hub + CMSIS-DAP 调试器 + CAN / RS485 通信主控一体板：单颗 `CH32V307RCT6`（DAPLink + 主控双角色）+ `CH343P` USB 串口 + `USB2514B` Hub。

> 遵循 **Xshared（X分享站）** 多领域开源工程规范（`hardware/` + `firmware/` + `software/`）。

## v1.0 维护版与 v1.2 开发版

硬件采用 v主版本.次版本。固件和上位机各自使用 v主版本.次版本.迭代号，前两位标识适配系列，第三位独立递增。S20 等编号仅用于研发记录。

| 硬件 | 固件 | 对应上位机 |
|---|---|---|
| v1.0 | Xhub-Firmware-v1.0.0.bin | Xhub-tool-v1.0.0.exe |
| v1.2 | Xhub-Firmware-v1.2.0.bin | Xhub-tool-v1.2.0.exe |

上位机 v1.2.0 额外兼容 v1.0.x。以 versions.json 为准，发布新固件时应分配新的 USB bcdDevice 并保留历史映射。目标硬件由固件映射得出，烧录前仍需核对实板。

主控固件使用 USB FS（`usb_bcdDevice: 010d`），支持经典 CAN、RS485 通用透传与单标准 CAN ID 硬件周期发送；配套 PySide6 上位机与 Python SDK（含 ROS 2 示例）。v1.1 跳过。v1.2 使用 USB 版本 0120，详见 [板级差异与构建](docs/hw-v1.2.md)。

| 入口 | 用途 |
|---|---|
| [versions.json](versions.json) | 当前固件/工具版本与 SHA-256 基线 |
| [software/README.md](software/README.md) | PySide6 上位机、Python SDK 与 BOOT 烧录说明 |
| [hardware/datasheets.md](hardware/datasheets.md) | 核心芯片与立创器件索引 |
| [scripts/stages/s20/README.md](scripts/stages/s20/README.md) | 100 Hz～5 kHz 硬件周期与台架数据 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 阶段进度与待验证项 |
| [CHANGELOG.md](CHANGELOG.md) | 版本演进记录 |

## 目录结构

| 目录 | 内容 |
|---|---|
| `firmware/` | 单芯片固件：CMSIS-DAP（USBHS + CherryUSB）+ 主控功能（USBFS + TinyUSB + RS485 + CAN），`third_party/` 锁定上游 |
| `software/` | PySide6 + Fluent-Widgets + pyqtgraph 分层上位机（`gui/`）、Python SDK（`sdk/`）与 ROS 2 / vcan 桥接（`ros2/`） |
| `tests/` | 顶层离线回归测试入口（SDK、ISP 守卫、GUI 分层） |
| `hardware/` | 开源硬件资料索引（`datasheets.md`；发布时按需放入 `lceda/`、`schematic/`、`pcb/`、`bom/`） |
| `docs/` | 研发路线、固件计划、引脚与 PCB 笔记、手册索引（大体积 PDF 放 `.local/`） |
| `scripts/` | 离线可复现构建（`baseline.py`）、ISP 预检（`isp.py`）与阶段台架脚本（`stages/`） |
| `media/` | Xshared 展示图、架构图与演示素材 |

## 快速开始（离线构建与测试）

构建环境：CMake、Ninja、WCH RISC-V GCC 12.2.0（通过 `WCH_GCC_BIN` 指定，或自动检测本机 MRS 3.1）。根目录执行：

```powershell
python scripts/baseline.py
python scripts/isp.py check
```

上位机与 Python SDK（Python 3.12，Windows 主控接口需 WinUSB，DAPLink 使用独立接口）：

```powershell
python -m pip install -r software/requirements-build.txt
python software/gui/app.py
```

## 单芯片双 USB 栈架构

| 角色 | 控制器 | 引脚 | 中断 | 协议栈 | Hub 端口 |
|---|---|---|---|---|---|
| CMSIS-DAP | USBHS | PB6/PB7 | `USBHS_IRQn` (85) | CherryUSB (`usb_dc_usbhs.c`) | Port1 |
| 主控 | USBFS | PA11/PA12 | `USBFS_IRQn` (83) | TinyUSB (`dcd_ch32_usbfs.c`) | Port2 |

## 台架验证摘要

- 已验证：双路 USB 枚举、CAN 与 RS485 外部对测；1 kHz CAN 硬件周期 + 4 Mbps RS485 并发时，主机测得 CAN 周期间隔绝对误差 P99 为 `85 µs`。
- 待验证：独立硬件时间戳、实物拔线、故障总线恢复与 DAP SWD 并发。
- 提示：外供故障未触发时固件会使能对外供电，接入负载前请核实。

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
