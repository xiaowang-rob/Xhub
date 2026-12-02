# X Hub

USB 2.0 四口 Hub 硬件与固件工程：CH32V307RCT6（DAPLink + 主控双角色）+ CH343P USB 串口 + USB2514B Hub。

## 目录

| 目录 | 内容 |
|---|---|
| `Xhub/` | 单芯片固件：CMSIS-DAP（USBHS）+ 主控功能（USBFS + 统一协议 + RS485 + CAN） |
| `Xhub/third_party/` | 上游代码（CherryUSB、CherryDAP、CherryRB、TinyUSB），锁定版本、整目录替换式升级 |
| `docs/` | 硬件设计基线、数据手册、固件实现计划 |
| `design/` | EDA 原理图数据、回读证据、检查报告 |
| `jlcmcp/` | 嘉立创 EDA MCP 工具（PCB / 计算） |
| `.tools/easyeda/` | easyeda CLI、daemon 与连接器 |

## 架构说明

原 `Xhub-Core/`（CH32F203C8T6，ARM Cortex-M3）已合并进 `Xhub/`（CH32V307RCT6，RISC-V），
DAP 和主控共用一颗 MCU。固件启动后持续处理主控任务，DAP 在 USBHS 完成配置后处理请求。

两路 USB 各用独立控制器与独立协议栈：

| 角色 | 控制器 | 引脚 | 中断 | 协议栈 | Hub 端口 |
|---|---|---|---|---|---|
| CMSIS-DAP | USBHS | PB6/PB7 | `USBHS_IRQn` (85) | CherryUSB `usb_dc_usbhs.c` | Port1 |
| 主控 | USBFS | PA11/PA12 | `USBFS_IRQn` (83) | TinyUSB `dcd_ch32_usbfs.c` | Port2 |

Release 构建已链接两套 USB 栈及各自的中断入口。双路枚举和同时通信待实板验证。

## 构建

```bash
cmake -S Xhub -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 4
```

工具链：MRS `riscv-wch-elf-gcc` 12.2.0；目标 `CH32V307RCT6`（256K Flash / 64K RAM）。

## 文档

- 历史硬件设计资料：`docs/X_Hub_CH32F203RCT6_Hardware_Design_Guide_V1.0.md`
  （双 MCU 阶段，当前引脚与供电见下方固件进度）
- 固件实现计划：`docs/X_Hub_Firmware_Implementation_Plan_V1.0.md`
- 引脚复用与 PCB 布局经验：`docs/X_Hub_Pin_Mux_and_PCB_Layout_Notes.md`
- 当前原理图基线与固件进度：`Xhub/PROGRESS.md`

## 当前状态（2026-12-02）

- 固件可交叉编译，FLASH 56300 B / 256 KB，RAM 35644 B / 64 KB；**尚未实板验证**。
- DAP：USBHS CMSIS-DAP，目标 SWDIO/SWCLK/NRST 为 PA2/PA3/PA1，PB3/PB4 为 DAP 状态灯。
- 主控：USBFS + TinyUSB Vendor、统一帧协议、RS485 非阻塞发送、CAN 中断接收。

- 最近一次 EDA 回读（2026-11-30）确认单 MCU 原理图和四层 `PCB1`，内层为 `GND`、`POW`。本次 EDA 连接器未接入，PCB 进度、阻抗叠层和 DRC 待回读。
- 外供 5 V / 3.3 V 由 U5 和 U14 提供。固件默认关闭外供，开关策略及连续负载能力待验证。
