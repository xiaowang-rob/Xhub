# X Hub 固件进度

当前版本为 V1.0 S20-dev1。源码与已烧录固件按 [版本清单](../versions.json) 校验。已完成 CAN、RS485、硬件周期及双路并发台架验证。详见 [S20 实测](../scripts/s20/README.md) 和 [路线图](../docs/ROADMAP.md)。

## 2026-12-02 历史记录

- 目标 MCU：CH32V307RCT6（LQFP64，256 KB Flash / 64 KB RAM）
- 固件来源：`prosper00/CH32V305-DAPLink-HS`（WCH-LinkE 替代固件，USB HS）
- 本地源仓库：`/home/wxd/github/CH32V305-DAPLink-HS`
- 本工程：`Xhub/`（根目录即 CMake 工程），CLion CMake
- 角色：CMSIS-DAP（USBHS）+ 主控功能（USBFS + 统一协议 + RS485 + CAN），单颗 CH32V307RCT6

固件核查日期为 2026-12-02，硬件内容沿用 2026-11-30 的 EDA 回读。此次 daemon 已启动，尚无 EDA 窗口接入。

## 硬件对应

| 信号 | 引脚 | 说明 |
|---|---|---|
| 目标 SWCLK | PA3 (17) | `TARGET_SWCLK` |
| 目标 SWDIO | PA2 (16) | `TARGET_SWDIO` |
| 目标 NRST | PA1 (15) | `TARGET_NRST`，开漏 |
| USBHS DM/DP | PB6/PB7 (58/59) | 接 Hub Port1 |
| 自身 SWD | PA13/PA14 (46/49) | 烧录排针 |
| HSE | OSC_IN/OUT (5/6) | 8 MHz 石英晶体 |
| 目标电平 | — | 固定 3.3 V，不引出 VTref |

## 原理图回读基线（2026-11-30）

整图回读包含 87 个元件、71 条网络。U6 为单颗 CH32V307RCT6。除上表外，板级映射为：

| 功能 | 引脚 | 去向 |
|---|---|---|
| USBFS | PA11/PA12 | Hub Port 2 |
| RS485 | PC10 TX、PC11 RX、PC12 DE | USART3 部分重映射，DMA1 CH2 TX / CH3 RX。接 U4 的 D、R、DE 与 RE# |
| CAN1 重映射 2 | PB9 TX、PB8 RX | U2 的 TXD、RXD |
| Hub 复位及主控状态灯 | PC0、PD2 | 低有效 |
| 外供开关 | PA4 EN、PA5 FAULT# | U5，启用策略待定，固件初始化保持关闭 |

U5 经 U14 专用 LDO 产生外供 3.3 V。U9 的 1、2、6 脚分别为外供 5 V、3.3 V 和地。U11 由 Hub 控制 Port 4。U5、U11 的 ILIM 电阻均为 52.3 kΩ / 1%，按支路典型 500 mA 设计。上游总电流与 U14 连续输出热限制仍需验证。

待处理项包括 U5 EN 硬件下拉、FAULT# 外部上拉、两颗 ILIM 电阻位号、H1 六个未连接脚以及四个 LED 位号。新版 MCU 换脚后另有八个旧脚缺少 NC 标记。全页原理图门禁在 layout-lint 阶段因宿主活动文档不可用而中断，官方 DRC 仍待运行。

## 工程结构

```
Xhub/
├── BSP/
│   ├── swd/DAPHost/        SWD bit-bang 主机实现
│   └── usb/core/           主控 USBFS（TinyUSB Vendor）+ 1 ms 时基
├── third_party/            上游代码，整目录锁定版本，禁止就地修改
│   ├── CherryUSB/          DAP 侧 USB 设备栈（usb_dc_usbhs.c，USBHS）
│   ├── CherryDAP/          CMSIS-DAP 命令与描述符
│   ├── CherryRB/           环形缓冲
│   └── tinyusb/            主控侧 USB 设备栈（dcd_ch32_usbfs.c，USBFS）
├── Core/                   RISC-V 内核启动代码
├── Debug/                  延时与 printf
├── LD/Link.ld              256K Flash / 64K RAM
├── Peripheral/             CH32V30x 标准外设库
├── Startup/                startup_ch32v30x_D8C.S
├── User/
│   ├── core/               主控业务：协议层、RS485、CAN、板级、应用入口
│   └── ...                 main / DAP_config / usb_config / usb2uart
├── CMakeLists.txt
└── PROGRESS.md
```

## 双 USB 栈分工

CH32V307 有两路独立 USB 设备控制器，因此 DAP 与主控可以在同一颗芯片上同时工作：

| 角色 | 控制器 | 引脚 | 中断 | 协议栈 | Hub 端口 |
|---|---|---|---|---|---|
| CMSIS-DAP | USBHS | PB6/PB7 | `USBHS_IRQn` (85) | CherryUSB | Port1 |
| 主控 | USBFS | PA11/PA12 | `USBFS_IRQn` (83) | TinyUSB | Port2 |

2026-12-02 干净构建确认两栈能链接，USBHS 与 USBFS 各有独立的中断入口。
初始化后直接进入主循环，主控持续轮询，DAP 在 USBHS 完成配置后处理。

注意：两个库都是**单实例**（CherryUSB 是 `usbd_initialize(void)`；TinyUSB 的 WCH dcd 丢弃 `rhport`
并硬编码寄存器基址），所以不能靠其中一个库去驱动两路 USB，必须一个控制器配一个栈。

## 构建

工具链：MRS 自带 `riscv-wch-elf-gcc` 12.2.0

```bash
cmake -S Xhub -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 4
```

产物：`build/Xhub.elf`、`.hex`、`.bin`。

2026-12-02 在仓库根目录进行的干净 Release 构建结果：

```
FLASH 56300 B / 256 KB (21.48%)
RAM   35644 B / 64 KB  (54.39%)
```

## 已做的移植

| 文件 | 修改 |
|---|---|
| `User/DAP_config.h` | `PIN_CLK=PA3`、`PIN_DIO=PA2`、`PIN_nRESET=PA1`；`DAP_JTAG=0`；`CPU_CLOCK=96 MHz`；PB3/PB4 为 DAP 状态灯 |
| `LD/Link.ld` | CH32V307 的 256 KB Flash / 64 KB RAM |
| `User/main.c` | 保留 SWD（`AFIO->PCFR1` SWJ_CFG=010）；由板级初始化管理外供 EN |
| `CMakeLists.txt` | RISC-V GCC 12.2.0、D8C 启动；WCH-LinkE 替代固件（USB HS） |
| 目录 | CherryUSB/CherryDAP/CherryRB 移到 `third_party/`，DAPHost 移到 `BSP/swd/`，`Ld` 改为 `LD` |

## 主控功能融合（2026-11-28）

原独立工程 `Xhub-Core/`（CH32F203C8T6，ARM Cortex-M3）已整体合并进本工程并删除，主控与 DAP 同芯片同时运行。

| 文件/目录 | 内容 |
|---|---|
| `User/core/` | 协议层（`protocol.c`）、RS485、CAN、板级引脚（`board.c`）、应用入口（`core_app.c`） |
| `BSP/usb/core/` | 主控 USBFS 的 TinyUSB 配置、描述符、Vendor 收发、TIM2 1 ms 时基 |
| `third_party/tinyusb/` | TinyUSB 0.21.0，只编译 `tusb.c`/`common/tusb_fifo.c`/`device/usbd.c`/`class/vendor/vendor_device.c`/`portable/wch/dcd_ch32_usbfs.c` |
| `CMakeLists.txt` | 加入 `User/core/*.c`、`BSP/usb/core/*.c` 与上述 TinyUSB 源；include 加 `third_party/tinyusb/src`、`BSP/usb/core` |

融合时的关键适配：

| 项目 | 处理 |
|---|---|
| MCU 宏 | `CFG_TUSB_MCU` 从 `OPT_MCU_CH32F20X` 改为 `OPT_MCU_CH32V307`；`CFG_TUD_WCH_USBIP_USBFS=1`、`..._USBHS=0` |
| USB 引脚 | 主控从 PB6/PB7 改到 **PA11/PA12**（PB6/PB7 归 DAP 的 USBHS） |
| USBFS 时钟 | `RCC_USBFSCLKConfig(PLLCLK_Div2)` → PLL 96 MHz / 2 = 48 MHz |
| 中断入口 | `USBFS_IRQHandler`（IRQn 83）直接写在 `bsp_usb.c` 里调 `tusb_int_handler(0, true)`，不经 `ch32v30x_it.c` 转发 |
| 1 ms 时基 | 不能用 SysTick（`Debug/debug.c` 的 `Delay_Us/Ms` 忙等占着 SysTick 比较器），改用 **TIM2 更新中断** |
| 板级引脚 | RS485 DE = PC12、Hub `RESET_N` = PC0、状态 LED = PD2 |

## 未验证

- CMSIS-DAP 在电脑上的枚举；
- 读目标 IDCODE、SWD 速率；
- 通过 U9 的 TARGET SWD 和 NRST 烧录目标板；
- 目标板 3.3 V 电平匹配（VTref 未引出）；
- 主控 USBFS（PA11/PA12）在 Hub Port2 上的枚举与 Vendor 收发；
- DAP 未配置时，USBFS 仍能枚举并响应 `PING`；
- RS485 默认 115200 bps 双向通信及 DE 时序，CAN 默认 500 kbps 对测；
- 两路 USB 同时通信及外供电流与温升。

## 注意

- 固件默认 VID/PID 为 CMSIS-DAP 标准 `0x0D28/0x0204`；主控侧仍是占位的 `0x1209/0x0001`（pid.codes 测试号），量产前必须替换。
- `uartx_preinit()` 和 DAP USB-串口轮询已从启动路径移除。USART3 由 RS485 独占，CH343P 仍提供独立 USB-UART。DAP USB 描述符仍保留上游 CDC 接口。
- 修改 `DAP_config.h` 的引脚后，必须同步检查 `PORT_*`、`PIN_*` 里的 GPIO 端口与 CFGLR/CFGHR 位移。
- PCB 布局需要换脚时，以芯片手册为准选择映射，并同步更新原理图、PCB 网络和固件。
