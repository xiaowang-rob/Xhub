# XHub 工程技术约束

本文件仅记录 XHub 工程自身的技术红线、构建与验证命令。

## 版本规则
硬件使用 vX.Y，固件和上位机使用 vX.Y.Z。固件前两位对应硬件，上位机前两位对应固件系列，Z 独立递增。额外兼容系列在 versions.json 明示。保留历史研发阶段号和旧镜像校验。发布文件采用 Xhub-Firmware-vX.Y.Z.bin 和 Xhub-tool-vX.Y.Z.exe。

## 1. 目录职责
- `firmware/`：单芯片 `CH32V307RCT6` 固件（CMSIS-DAP + CAN/RS485 主控）。
- `firmware/third_party/`：上游锁定代码（CherryUSB、CherryDAP、CherryRB、TinyUSB）。**禁止就地修改上游源码**；适配放 `firmware/BSP/`，升级按整目录替换。
- `software/`：PySide6 + PySide6-Fluent-Widgets + pyqtgraph 分层上位机（`software/gui/`）、Python SDK（`software/sdk/`）与 ROS 2 / vcan 桥接（`software/ros2/`）。
- `tests/`：顶层离线回归测试入口（汇总 SDK 单测、ISP 守卫与 GUI 分层自检）。
- `hardware/`：开源硬件资料索引（`datasheets.md`；待导出发布包后按需建立 `lceda/`、`schematic/`、`pcb/`、`bom/`）。EDA Skill 与工具由工作站集中管理，不内置于本仓库。
- `scripts/`：`baseline.py`（离线构建与哈希校验）、`isp.py`（ISP 预检/烧录守卫）、`stages/`（S1–S20 历史台架脚本）。
- `.local/`：本机大产物与历史构建（已 gitignore，不提交）。

## 2. 硬件与双 USB 栈硬红线
- 单颗 U6 `CH32V307RCT6`：RS485 为 USART3 部分重映射（PC10 TX / PC11 RX / V1.0 PC12 DE / V1.2 PA15 DE）；CAN1 为 PB9 TX / PB8 RX（V1.2 PA0 STB，PC12 与 PD2 仅作电流检测输入）；DAP 目标 SWDIO/SWCLK/NRST 为 PA2/PA3/PA1。
- **两路 USB 协议栈严格物理隔离，严禁交叉**：
  - `CMSIS-DAP` → `USBHS`（PB6/PB7，`USBHS_IRQn` 85）→ **CherryUSB**（`usb_dc_usbhs.c`）→ Hub Port1
  - `主控通信` → `USBFS`（PA11/PA12，`USBFS_IRQn` 83）→ **TinyUSB**（`BSP/usb/core/bsp_usb.c`）→ Hub Port2
  - 主控业务中断（USART3 / DMA1_CH2 / CAN1）统一在 `firmware/User/ch32v30x_it.c`。
- 原理图/PCB 变更以嘉立创 EDA 实时回读与官方 DRC 为准；引脚与 flag 重叠不算连接，必须 `pin → 非零导线 → flag/port`；器件参数必须引用真实数据手册。
- 固件在无外供故障时会使能对外供电，实板接入负载前必须核实。

## 3. 离线构建与测试命令（不触碰硬件）

Windows X-Robotics 工作站先点加载 D:/X-Robotics/Workstation/launchers/Enter-XProjects.ps1。测试前分别构建 --hw 1.0 和 --hw 1.2。
```powershell
# 1. 固件可复现 Release 构建与 SHA-256 基线校验
python scripts/baseline.py

# 2. ISP 离线哈希预检（不访问设备）
python scripts/isp.py check

# 3. 统一离线回归测试（含 SDK、ISP 守卫与 GUI 分层）
python -m unittest discover -s tests -p "test_*.py"
```

## 4. 烧录与硬件操作边界
- 任何烧录、芯片擦除、上电带载动作须逐次人工确认目标与停止方式。
- `docs/archive/` 中的旧双 MCU（CH32F203）文档不作现行引脚或架构依据。
