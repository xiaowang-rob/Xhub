# X Hub

USB 2.0 四口 Hub 硬件与固件工程：CH32V307RCT6（DAPLink + 主控双角色）+ CH343P USB 串口 + USB2514B Hub。

## V1.0 研发版 · S20-dev1

当前主控固件使用 USB FS，设备版本 010d。支持经典 CAN、RS485 通用透传，以及单个标准 CAN ID 的硬件周期发送。V1.1 硬件适配和电机专用模式留待后续开发。

| 入口 | 用途 |
|---|---|
| [版本与哈希](versions.json) | 当前固件和 RC2 历史基线 |
| [Xhub-tool](Xhub-tool/README.md) | PySide6 上位机、Python SDK 与 BOOT 烧录 |
| [硬件周期与台架数据](scripts/s20/README.md) | 100 Hz～5 kHz 短测、1 kHz 长测和停发验证 |
| [研发路线](docs/ROADMAP.md) | 阶段进度与待验证项 |
| [构建与台架说明](scripts/README.md) | 离线检查和隔离测试 |

## 快速开始

使用 CMake、Ninja 和 WCH RISC-V GCC 12.2.0。通过 WCH_GCC_BIN 指向工具链 bin 目录，已安装 MRS 3.1 的 Windows 电脑也可使用自动检测。根目录执行以下命令，生成 build/verified/Xhub.bin 并校验版本清单，不操作硬件。

```sh
python scripts/baseline.py
python scripts/isp.py check
```

上位机使用 Python 3.12。以下命令在仓库根目录运行。Windows 主控接口需 WinUSB，DAPLink 使用独立接口。配套烧录工具、EXE 和固件镜像保留在本地，源码仓库不包含这些生成物。

```sh
python -m pip install -r Xhub-tool/requirements-build.txt
python Xhub-tool/sdk/xhub_qt.py
```

## 目录

| 目录 | 内容 |
|---|---|
| `Xhub/` | 单芯片固件：CMSIS-DAP（USBHS）+ 主控功能（USBFS + 统一协议 + RS485 + CAN） |
| `Xhub/third_party/` | 上游代码（CherryUSB、CherryDAP、CherryRB、TinyUSB），锁定版本、整目录替换式升级 |
| `docs/` | 硬件设计基线、数据手册、固件实现计划 |
| `design/` | EDA 原理图数据、回读证据、检查报告 |
| `.tools/easyeda/` | easyeda CLI、daemon 与连接器 |

## 架构说明

原 `Xhub-Core/`（CH32F203C8T6，ARM Cortex-M3）已合并进 `Xhub/`（CH32V307RCT6，RISC-V），
DAP 和主控共用一颗 MCU。固件启动后持续处理主控任务，DAP 在 USBHS 完成配置后处理请求。

两路 USB 各用独立控制器与独立协议栈：

| 角色 | 控制器 | 引脚 | 中断 | 协议栈 | Hub 端口 |
|---|---|---|---|---|---|
| CMSIS-DAP | USBHS | PB6/PB7 | `USBHS_IRQn` (85) | CherryUSB `usb_dc_usbhs.c` | Port1 |
| 主控 | USBFS | PA11/PA12 | `USBFS_IRQn` (83) | TinyUSB `dcd_ch32_usbfs.c` | Port2 |

V1.0 已完成双路枚举、CAN 与 RS485 外部对测。1 kHz 周期发送与 4 Mbps RS485 并发时，主机测得 CAN 周期间隔绝对误差 P99 为 85 µs。硬件时间戳、实物拔线和故障总线恢复仍需验证。历史资料见 [S0](docs/S0.md) 和 [固件记录](Xhub/PROGRESS.md)。外供故障未触发时固件会使能外供，接入负载前请核实。
