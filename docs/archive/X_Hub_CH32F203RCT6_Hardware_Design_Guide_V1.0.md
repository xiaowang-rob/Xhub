# X Hub V1 — CH32F203C8T6 主控硬件设计指导

- 文档版本：V1.0
- 日期：2026-11-27
- 主控型号：WCH CH32F203C8T6
- 封装：LQFP48（7 mm × 7 mm）
- 文档范围：主控 MCU 最小系统、时钟、启动/复位、SWD、USB、CAN、RS485、Hub 管理、DMA 与固件初始化
- 状态：双 MCU 阶段的历史设计资料。2026-11-30 回读的单 MCU 引脚、供电和验收状态见 [固件进度与硬件基线](../../firmware/PROGRESS.md)。

> 本文面向 X Hub V1。USB2514B 的供电架构、端口分配与绑带策略见 §9.3；CH32V307 DAP 见 §9.4；CH343P 见 §9.5。上述外围仍须按各自数据手册复核，晶振、复位、ESD、去耦布置以原理图与回读证据为准。CAN/RS485 收发器外围仍待单独审查。本文不把尚未实测的 4 Mbps RS485、USB 时钟和总线稳定性描述为已验证结果。

---

# 1. 设计目标与已确认约束

## 1.1 X Hub 主控职责

CH32F203C8T6 负责：

- USB FS Device：作为 USB2514B 下行端口上的独立 USB 设备连接到电脑。
- RS485：半双工 UART，最高目标波特率 4 Mbps，可配置较低波特率。
- CAN：保留 1 路经典 CAN 2.0B。
- USB Hub 管理：控制 USB2514B 复位；如最终采用 SMBus/I²C 配置，则通过 I²C 配置。
- 板级状态管理：LED、电源状态、故障状态等。
- 与 DAP MCU、USB-TTL 芯片之间的逻辑协作：两者都是 Hub 下游 USB 设备，主控作为 USB Device 无法主动与它们通信；实际协作由主机侧软件通过 USB 完成，主控固件不参与。

## 1.2 已冻结决策

| 项目 | 决策 |
|---|---|
| MCU | CH32F203C8T6 |
| 封装 | LQFP48 |
| USB | MCU USBFS（PB6/PB7）Device → USB2514B Port2 |
| CAN | 经典 CAN 2.0B，保留 |
| RS485 | USART，最高 4 Mbps，可配置低波特率 |
| RTC 低速晶振 | 不安装 32.768 kHz 晶振 |
| 调试 | 保留 SWDIO、SWCLK、NRST |
| CAN1 引脚 | 重映射至 PB8/PB9 |
| RS485 UART | USART2，PA2/PA3 |
| RS485 DE | PB0 GPIO |
| Hub 控制 | PB1 RESET；strap-only，不使用 I²C |

## 1.3 芯片资源基线

CH32F203C8T6 属于 CH32F20x_D6 中小容量系列。按 WCH 产品资料及对应系列手册：

- ARM Cortex-M3，最高系统主频 144 MHz。
- **64 KB Flash / 20 KB SRAM**。
- **VDD 与 VIO 共用（`VDD_VIO`）**，没有独立 GPIO 电源域。
- **1 组 DMA，8 个通道**（无 DMA2）。
- **4 组 USART/UART**。
- 1 路 CAN 2.0B Active。
- **USBD（PA11/PA12）+ USBFS（PB6/PB7）**；本版使用 USBFS。
- 2 路 I²C、2 路 SPI、2 路 ADC 等资源。

官方产品页：https://www.wch.cn/products/CH32F203.html

对应资料：
- 数据手册：`docs/C5341183_单片机(MCU-MPU-SOC)_CH32F203C8T6_规格书_WJ1212168.PDF`
- 参考手册：CH32FV2x_V3xRM，WCH 下载入口：https://www.wch.cn/downloads/CH32FV2x_V3xRM_PDF.html
- 评估例程：CH32F20xEVT，WCH 产品页“开发资料”入口。

---

# 2. 总体连接架构

```text
                         USB 上行 Type-C
                                │
                         USB2514B Hub
          ┌─────────────────────┼──────────────────────┐
          │                     │                      │
       Port1                 Port2                  Port3
          │                     │                      │
     CH32V307 DAP         CH32F203C8T6             CH343P
                                │
                   ┌────────────┼─────────────┐
                   │            │             │
                 USB FS       USART2         CAN1
                PB6/PB7       PA2/3        PB8/PB9
                   │            │             │
                Hub Port2    THVD1450      TCAN1042
                                │             │
                             RS485 A/B      CANH/L
```

USB2514B Port4 接 X Hub 的下行 USB-C 目标板接口。目标板 D+/D- 必须经 Hub Port4，不得与 CH32F203 的 USB D+/D- 并联。

供电路径见 §9.3：上行 VBUS 经 LDO 产生 3V3 供 Hub 与三路板载设备，仅 Port4 经 5V 端口开关供电。

---

# 3. USB 与 CAN 引脚冲突：结论及解决方案

## 3.1 冲突原因

CH32F203 的 USB 数据线与 CAN1 默认引脚复用：

| 功能 | 默认引脚 |
|---|---|
| USB_DM | PA11 |
| USB_DP | PA12 |
| CAN1_RX | PA11 |
| CAN1_TX | PA12 |

所以如果 CAN1 使用默认映射，PA11/PA12 就不能同时连接 USB。本版 USB 已改用 PB6/PB7，但 CAN1 仍保留重映射，避免以后改回 PA11/PA12 时发生冲突。

## 3.2 正确方案：CAN1 重映射

CH32F203 的 `AFIO_PCFR1.CAN1_RM[1:0]` 支持将 CAN1 映射到 PB8/PB9：

| CAN1_RM[1:0] | CAN1_RX | CAN1_TX |
|---|---|---|
| `00b` | PA11 | PA12 |
| `10b` | PB8 | PB9 |
| `11b` | PD0 | PD1 |

本项目选择 `10b`：

- PB8 → CAN1_RX
- PB9 → CAN1_TX
- **改图后**：PA11/PA12 让给主控 USBFS（见文首变更说明），CAN1 仍走 PB8/PB9 重映射，两者不争脚

因此，**USB 与 CAN1 可以同时工作**。这不是两个外设同时争用一组引脚，而是通过 AFIO 重映射让 CAN1 使用另一组物理引脚。

固件必须在初始化 CAN GPIO/外设时完成 CAN1 重映射。不要只修改原理图而忘记修改 AFIO 配置。

## 3.3 PB8/PB9 与 I²C1 的关系

I²C1 也存在引脚重映射：

| I2C1_RM | SCL | SDA |
|---|---|---|
| `0` 默认 | PB6 | PB7 |
| `1` 重映射 | PB8 | PB9 |

因此本项目采用：

- CAN1：PB8/PB9。
- I²C1：PB6/PB7 默认映射。

不要将 I²C1 重映射到 PB8/PB9，否则会与 CAN1 冲突。

---

# 4. 主控完整功能 Pin Map

下表中的封装脚号按 **CH32F203C8T6 LQFP48** 引脚定义整理。原理图录入时仍需与所用 EDA 器件库的 Pin Number / Pin Name 逐脚交叉检查。

## 4.1 核心通信接口

| MCU 引脚 | LQFP48 脚号 | MCU 功能 | 原理图网络名 | 连接 |
|---|---:|---|---|---|
| PA2 | 12 | USART2_TX | `MCU_RS485_TX` | THVD1450 DI |
| PA3 | 13 | USART2_RX | `MCU_RS485_RX` | THVD1450 RO |
| PB0 | 18 | GPIO | `MCU_RS485_DE` | THVD1450 DE 与 /RE 控制逻辑 |
| PB6 | 42 | USBFS_DM | `USBFS_DM` | USB2514B Port2 DM |
| PB7 | 43 | USBFS_DP | `USBFS_DP` | USB2514B Port2 DP |
| PB8 | 45 | CAN1_RX | `MCU_CAN_RX` | TCAN1042 RXD |
| PB9 | 46 | CAN1_TX | `MCU_CAN_TX` | TCAN1042 TXD |
| PB1 | 19 | GPIO | `MCU_HUB_RESET_N` | USB2514B RESET_N 控制 |
| PA0 | 10 | GPIO | `MCU_LED_STATUS` | 状态 LED，**低电平点亮** |
| PA11 | 32 | — | — | 旧方案 NC；**改图后作 `USBFS_DM` → Hub Port2** |
| PA12 | 33 | — | — | 旧方案 NC；**改图后作 `USBFS_DP` → Hub Port2** |

> C8T6 没有 PC0/PC1：原 PC0（Hub 复位）改到 **PB1**，原 PC1（LED）改到 **PA0**。

## 4.2 SWD 调试接口

| MCU 引脚 | LQFP48 脚号 | 网络名 | 连接 |
|---|---:|---|---|
| PA13 | 34 | `MCU_SWDIO` | SWDIO |
| PA14 | 37 | `MCU_SWCLK` | SWCLK |
| NRST | 7 | `MCU_NRST` | 不复用进 1×4 排针；另留测试点 |
| GND | 多脚 | `GND` | 调试器地 |
| USB_UP_VBUS_5V | 电源网络 | `USB_UP_VBUS_5V` | 排针 pin 1（5 V，不是 3V3） |

本版两颗 CH32（CH32F203C8T6 主控、CH32V307RCT6 DAP）的 SWD 均采用 **1×4、2.54 mm 排针**，脚序以现有原理图为准：

| 脚序 | 信号 | 连接 |
|---:|---|---|
| 1 | `USB_UP_VBUS_5V` | 上行 VBUS 5 V；**不是 3V3，接线前必须核对丝印** |
| 2 | `GND` | 地 |
| 3 | `SWCLK` | 主控 PA14（pin 37）/ DAP PA14（pin 49） |
| 4 | `SWDIO` | 主控 PA13（pin 34）/ DAP PA13（pin 46） |

- 1×4 不引出 NRST：复位依赖上电复位或调试器软复位；需要硬件复位时另留 `NRST` 测试点。
- 排针脚序以 PCB 丝印为准；两板排针定义保持**完全一致**，避免同一调试器接错。
- **电平警告**：现有原理图把排针 pin 1 接到 `USB_UP_VBUS_5V`。调试器 VTref/3V3 脚接 5 V 可能损坏调试器或目标；接线前必须确认调试器支持 5 V 参考，或改板时把 pin 1 改为 3V3。
- SWDIO/SWCLK 走线短，不加大电容；仅在调试稳定性需要时评估小阻值串联电阻。

PB3 可作为 TRACESWO 预留测试点，但 SWO 输出能力、复用冲突和调试器兼容性需要在固件/调试配置阶段确认；本版不将 SWO 作为必需功能。

## 4.3 备用 GPIO

| MCU 引脚 | LQFP48 脚号 | 建议网络名 | 备注 |
|---|---:|---|---|
| PA1 | 11 | `MCU_GPIO_PA1` | 备用 / ADC |
| PA4 | 14 | `MCU_GPIO_PA4` | 备用 |
| PA5 | 15 | `MCU_GPIO_PA5` | 备用 |
| PA6 | 16 | `MCU_GPIO_PA6` | 备用 |
| PA7 | 17 | `MCU_GPIO_PA7` | 备用 |
| PA8 | 29 | `MCU_GPIO_PA8` | 备用 |
| PA9 | 30 | `MCU_GPIO_PA9` | 备用（USART1_TX，可作调试串口） |
| PA10 | 31 | `MCU_GPIO_PA10` | 备用（USART1_RX） |
| PA15 | 38 | `MCU_GPIO_PA15` | 备用 |
| PB3 | 39 | `MCU_GPIO_PB3` | 备用 |
| PB4 | 40 | `MCU_GPIO_PB4` | 备用 |
| PB5 | 41 | `MCU_GPIO_PB5` | 备用 |
| PB10 | 21 | `MCU_GPIO_PB10` | 备用（I²C2 可选） |
| PB11 | 22 | `MCU_GPIO_PB11` | 备用（I²C2 可选） |
| PB12 | 25 | `MCU_GPIO_PB12` | 备用 |
| PB13 | 26 | `MCU_GPIO_PB13` | 备用 |
| PB14 | 27 | `MCU_GPIO_PB14` | 备用 |
| PB15 | 28 | `MCU_GPIO_PB15` | 备用 |
| PC13 | 2 | — | 受限：不能作为电流源驱动 LED |
| PC14 | 3 | — | 不安装 32.768 kHz 晶振 |
| PC15 | 4 | — | 不安装 32.768 kHz 晶振 |

未使用的 GPIO 不要全部直接悬空处理。按 WCH 数据手册建议设置未使用 IO 的状态；若作为测试点或预留接口，应标注默认状态并避免外部噪声导致误触发。

## 4.4 时钟、启动和电源引脚

| MCU 引脚 | LQFP48 脚号 | 网络名 | 连接/处理 |
|---|---:|---|---|
| VBAT | 1 | `MCU_VBAT` | 接 3V3（无后备电池） |
| PA0 | 10 | `MCU_LED_STATUS` | 状态 LED，低电平点亮 |
| PC13 | 2 | — | 未使用；配置为模拟输入或下拉 |
| PC14/OSC32_IN | 3 | — | 不安装 32.768 kHz 晶振 |
| PC15/OSC32_OUT | 4 | — | 不安装 32.768 kHz 晶振 |
| OSC_IN | 5 | `MCU_HSE_IN` | HSE 晶振输入 |
| OSC_OUT | 6 | `MCU_HSE_OUT` | HSE 晶振输出 |
| NRST | 7 | `MCU_NRST` | 复位网络 |
| VSSA | 8 | `GND_A` | 模拟地 |
| VDDA | 9 | `3V3_A` | 模拟电源 |
| BOOT0 | 44 | `MCU_BOOT0` | 默认下拉（建议 4.7 kΩ），预留测试点 |
| PB2/BOOT1 | 20 | `MCU_BOOT1` | 按启动模式表设置默认电平 |

> **状态 LED 在 PA0，低电平点亮。** PA0 为普通 GPIO，可直接驱动 LED（按 LED 电流核算限流电阻）。PC13 不再承担功能。

## 4.5 LQFP48 电源脚逐项核对表

| 脚号 | 引脚 | 网络建议 |
|---:|---|---|
| 1 | VBAT | `3V3` |
| 8 | VSSA | `GND` |
| 9 | VDDA | `3V3_A` |
| 23 | VSS_1 | `GND` |
| 24 | VDD_VIO_1 | `3V3` |
| 35 | VSS_2 | `GND` |
| 36 | VDD_2 | `3V3` |
| 47 | VSS_3 | `GND` |
| 48 | VDD_VIO_3 | `3V3` |

重点：
- **C8T6 的 VDD 与 VIO 共用（`VDD_VIO`），没有独立 VIO 域**；3.3 V 直接接 24、36、48。
- VDDA 经磁珠/RC 滤波接 `3V3_A`；即使没有模拟采样也必须正确供电。
- 所有 VDD/VDD_VIO/VDDA/VBAT/VSS/VSSA 脚均应逐项进入 ERC 检查。
- VSSA 与系统 GND 的连接结合地平面设计，不随意切割地平面。

# 5. 主控最小系统原理图

## 5.1 电源结构

建议电源网络先定义为：

```text
USB_UP_VBUS_5V
       │
       ├── 5V 端口开关 → Port4 VBUS（仅此一路，见 §9.3.4）
       │
       └── 3V3_REG（LDO，见 §9.3.1）
             ├── MCU_VDD
             ├── MCU_VDD_VIO（C8T6 VDD/VIO 共用）
             ├── MCU_VDDA（经滤波）
             ├── USB2514B VDD33 / VDDA33
             ├── CH32V307 DAP（Port1 板载设备）
             ├── CH343P（Port3 板载设备）
             └── 其他 3.3V 逻辑
```

> Port1～Port3 板载设备由 3V3 常供，不经 5V 端口开关；过流保护由 LDO 限流承担。详见 §9.3。

不要因为 MCU 本身功耗较小，就直接选一个很小的 LDO。X Hub 还有 USB Hub、DAP MCU、USB-UART、CAN/RS485 收发器及外部辅助电源输出，必须按整机峰值功耗、USB 上游可用电流、启动浪涌和温升做预算。

### 5.1.1 MCU 电源连接原则

- 每组 VDD 就近放置 100 nF 陶瓷去耦电容。
- VIO 电源脚就近去耦，具体电容数量按芯片推荐布局和封装脚分布确定。
- VDDA 通过磁珠或小阻值电阻/RC 网络从 3.3V 引入，VDDA-VSSA 附近放置 100 nF + 1 µF（具体以数据手册推荐为准）。
- MCU 电源入口附近放置 1～4.7 µF 局部储能电容。
- 去耦电容到 MCU 电源脚和地的回路尽量短。
- 不要将去耦电容放在远离芯片的位置后再用长线连接。

### 5.1.2 VIO 电源域

C8T6 的 **VDD 与 VIO 共用（`VDD_VIO`）**，没有独立 GPIO 电源域。X Hub 逻辑接口统一按 3.3 V 设计，`VDD_VIO` 直接接主 3V3。

必须检查：
- VIO 电压范围；
- VIO 与 VDD 的允许上电顺序；
- 当 VIO 未上电时外部接口是否会向 GPIO 注入电流；
- USB、CAN 收发器、RS485 收发器的逻辑电平是否与 VIO 一致。

## 5.2 HSE 外部时钟

建议首版使用 8 MHz HSE 晶振作为时钟方案候选，目标时钟树：

```text
HSE = 8 MHz
PLL = HSE × 18 = 144 MHz
SYSCLK = 144 MHz
HCLK = 144 MHz
PCLK1 = 72 MHz
PCLK2 = 144 MHz
USBCLK = PLL / 3 = 48 MHz
```

这组规划同时满足：
- 系统主频目标 144 MHz；
- USB FS 需要的 48 MHz；
- USART2 在 PCLK1=72 MHz 时可将 4 Mbps 作为理论精确分频目标。

**注意：** 这是一组待在 EVT/首板验证的时钟规划。投板前要用对应版本的 CH32F203 时钟树章节确认 HSE 输入条件、PLL 倍频范围、USB 分频选择、Flash 等待周期和 APB 上限。不要直接复制其他 CH32 型号的时钟初始化代码。

### 5.2.1 晶振布局

- 晶振靠近 OSC_IN/OSC_OUT。
- 晶振两端走线短且对称，远离 USB D+/D-、开关电源节点、CAN/RS485 高速边沿。
- 负载电容按晶振 CL、PCB 寄生电容和 MCU 振荡器要求计算，不要固定套用某个电容值。
- 若数据手册针对该型号/批次给出内置负载电容或特殊连接方式，优先按对应说明。
- 晶振地回路短，避免穿过高电流回流路径。
- 首板预留 HSE 测试/故障排查手段，但不要直接用高电容探头加载晶振脚。

## 5.3 USB 48 MHz 时钟

USB FS 需要精确的 48 MHz 时钟。CH32F203 的 USBD 时钟由 PLL 输出经 USB 预分频得到。

推荐的候选关系：

\[
144\text{ MHz}/3=48\text{ MHz}
\]

时钟初始化时必须同时验证：
- SYSCLK 实际为 144 MHz；
- USBCLK 实际为 48 MHz；
- USB 外设时钟门控已开启；
- USBD 复位释放；
- USB 设备驱动按 WCH EVT 的 CH32F203 对应例程初始化。

不要把“CPU 主频 144 MHz”本身等同于“USB 时钟一定正确”。

## 5.4 NRST 复位

建议：
- NRST 引出至 SWD 接口。
- NRST 设置上拉/复位电容时，严格按 WCH 推荐电路及调试器驱动能力确定。
- 若使用外部复位按键，按键接地，避免长线引入噪声。
- 避免大电容导致调试器无法可靠拉低/释放复位。
- 预留 NRST 测试点。

## 5.5 BOOT0 / BOOT1

启动模式按芯片手册的 BOOT 表配置。对 X Hub 固件，默认必须从用户 Code Flash 启动：

- BOOT0 默认下拉；CH32F203 数据手册注 4 建议外接 **4.7 kΩ 下拉**，保证上电期间为低电平。
- BOOT1/PB2 按默认 Flash 启动要求配置。
- BOOT0 测试点或焊盘用于进入系统 Bootloader。
- 不建议将 BOOT0 直接接到易受干扰的外部接口。
- 上电和复位时 BOOT 电平必须稳定，避免悬空。

如果后续需要 MCU 自身 USB/UART 系统 Bootloader 下载，应把进入 Bootloader 的方式写进生产测试和维修流程。

## 5.6 SWD 调试接口

本版 SWD 排针按现有原理图只引出 4 个信号：

| 脚序 | 信号 | MCU |
|---:|---|---|
| 1 | `USB_UP_VBUS_5V` | 上行 VBUS 5 V（不是 3V3，接线前核对丝印） |
| 2 | `GND` | GND |
| 3 | `SWCLK` | PA14（pin 49） |
| 4 | `SWDIO` | PA13（pin 46） |

- NRST 不进入排针，仅保留 `MCU_NRST` 网络/测试点；需要硬件复位时单独接。
- SWDIO/SWCLK 走线短，避免与高速开关节点平行。
- SWD 接口附近放置 GND 参考。
- 不要在 SWDIO/SWCLK 上加大电容。
- 若加串联电阻，仅在调试稳定性/EMI 需要时评估小阻值，不要默认加大阻值。
- PA13/PA14 不分配给普通外设。
- 量产测试时保留 SWD 烧录与救援能力。
- **电平警告**：排针 pin 1 为 5 V，不是 3V3；调试器参考电平必须按 5 V 处理或改板。

---

# 6. USB FS Device 连接 USB2514B

## 6.1 网络连接

| CH32F203 | USB2514B |
|---|---|
| PB6 / USBFS_DM | Port2_DM |
| PB7 / USBFS_DP | Port2_DP |
| GND | GND |

USB2514B 的 Port2 是 Hub 下行端口，CH32F203 作为 USB Device 接入该端口。

## 6.2 PCB 规则

- D+/D- 按 USB 2.0 FS 差分对布线。
- 目标差分阻抗按 USB 规范/板厂叠层控制，常见目标约 90 Ω differential，最终由叠层计算确定。
- D+、D- 等长、同层、紧耦合，尽量少过孔。
- 避免支线、测试点长 stub 和不必要的串联器件。
- ESD 器件靠近连接器/接口端放置；MCU 与 Hub 之间是否加保护按接口位置及系统 ESD 路径决定。
- 不要把 USB2514B Port4 目标板 D+/D- 直接并到 MCU PB6/PB7。

## 6.3 USB 设备固件

- 使用 WCH CH32F20x EVT 中对应 CH32F203 的 USB Device 示例作为起点。
- 确认 USB 描述符 VID/PID、Manufacturer、Product、Serial Number。
- USB 枚举成功后再启动应用层命令处理。
- USB 中断服务程序保持短小；耗时处理放到主循环/任务。
- 复位、挂起、恢复、断开重连均需验证。
- 通过 Hub 接入后，验证 Hub 上电、MCU 复位、热插拔和电脑睡眠恢复。

---

# 7. CAN 2.0B 接口

## 7.1 MCU 到收发器

| MCU | CAN 功能 | 收发器 |
|---|---|---|
| PB9 | CAN1_TX | TCAN1042 TXD |
| PB8 | CAN1_RX | TCAN1042 RXD |

固件设置 CAN1_RM=`10b`。

## 7.2 收发器侧设计

TCAN1042GVDRQ1 的外围电路按其具体订货型号数据手册落实：
- VCC 与 VIO 分别按器件版本要求连接。
- TXD/RXD 逻辑电平应与 MCU VIO 匹配。
- STB/EN 等模式控制脚按正常工作模式设定，不可悬空。
- CANH/CANL 接口附近布置 CAN 专用 TVS。
- 预留 120 Ω 终端电阻的可配置焊盘/跳帽；是否装配由总线拓扑决定。
- 如需分裂终端，按总线 EMI 目标评估。
- CAN 连接器提供 CANH、CANL、GND；是否提供隔离需在产品需求阶段确定。

## 7.3 固件配置

- Classic CAN 2.0B Active。
- 根据产品协议设定 11-bit 或 29-bit ID。
- 初始化 CAN1 前完成 AFIO 重映射。
- 过滤器配置应按实际协议规划。
- 接收中断只负责读取 FIFO/搬运消息，不在 ISR 中做复杂协议解析。
- 统计 Bus-Off、Error Passive、Error Warning、RX overflow。
- 提供 Bus-Off 恢复策略。

---

# 8. RS485 4 Mbps 接口

## 8.1 MCU 到收发器

| MCU | 功能 | THVD1450 |
|---|---|---|
| PA2 | USART2_TX | DI |
| PA3 | USART2_RX | RO |
| PB0 | GPIO_DE | DE 与 /RE 控制逻辑 |

USART2 使用默认映射。不要打开 USART2 重映射，否则 TX/RX 会移动到 PD5/PD6。

## 8.2 DE 与 /RE

半双工收发器常见控制逻辑：
- DE=1：驱动器使能，发送。
- /RE=0：接收器使能，接收。
- 若 DE 与 /RE 连接在一起，则逻辑高时发送、逻辑低时接收。

最终电路必须以 THVD1450 的引脚极性为准。建议：
- PB0 通过适当默认电阻保证 MCU 复位期间处于接收态。
- DE 控制线上避免悬空。
- MCU 上电默认 GPIO 输出低电平。
- 如收发器 DE 和 /RE 分开控制，应分别设计并明确真值表。

## 8.3 4 Mbps 波特率计算

候选时钟配置：

- PCLK1 = 72 MHz
- USART2 输入时钟 = PCLK1
- 目标 baud = 4 MHz

若 USART 波特率分频器采用 `USARTDIV = fCK / baud`，则：

\[
USARTDIV = 72\,000\,000/4\,000\,000=18
\]

即理论整数分频，理论波特率误差为 0。

但在确认以下内容前，4 Mbps 不能标记为已验证：
1. CH32F203 USART BRR 的实际定义与分频公式。
2. USART2 实际时钟源确实为 72 MHz。
3. WCH EVT/HAL 驱动对 BRR 的计算没有二次取整误差。
4. 外部晶振误差、温漂和时钟抖动满足目标。
5. THVD1450 在目标负载、总线长度、拓扑下满足信号完整性。

## 8.4 DMA 接收和发送

建议：
- RX：DMA 循环模式，环形缓冲区。
- TX：DMA 普通模式。
- 帧边界：USART IDLE 中断、协议长度字段或协议定义的帧间隔。
- 发送结束：DMA TC 后还必须等待 USART TC。
- USART TC 置位后再释放 DE，不能在 DMA TC 时立刻关闭驱动器。

推荐发送时序：

```text
RS485_DE = TX
    ↓
等待收发器 Driver Enable 建立时间
    ↓
启动 USART2_TX DMA
    ↓
DMA TC
    ↓
等待 USART TC（最后一个停止位真正发完）
    ↓
RS485_DE = RX
```

4 Mbps 下 8N1 的理论单向数据率约 400 kB/s。真实吞吐量会因协议开销、帧间隔、收发器延迟和主机处理速度下降。

## 8.5 物理层与 PCB

- A/B 线靠近接口布置 TVS。
- 根据总线拓扑配置 120 Ω 终端电阻。
- 偏置电阻只在总线需要的节点配置，避免多节点重复偏置导致负载过重。
- A/B 差分线尽量成对布线，减少支线。
- 连接器附近放置 ESD/浪涌保护。
- 如无隔离，明确 USB GND 与 RS485 GND 的连接策略及地电位差边界。
- 4 Mbps 是高于普通低速现场总线的目标速率，必须以实际线缆、节点数、终端、支线长度做首板误码测试。

---

# 9. USB 子系统：Hub 管理与端口设备

## 9.1 建议 MCU 信号

| MCU | 网络 | 功能 |
|---|---|---|
| PB1 | `MCU_HUB_RESET_N` | Hub 复位控制 |
| PB6 | `USBFS_DM` | 已改作 USBFS 数据线，不再作 I²C |
| PB7 | `USBFS_DP` | 已改作 USBFS 数据线，不再作 I²C |

## 9.2 设计注意

USB2514B 的配置方案必须先冻结：
- Strap 配置；
- SMBus/I²C 配置；
- 外部 EEPROM/OTP 等方案（如适用）。

不能在未确认 Hub 配置模式前，就把 I²C 当成必需连接。若最终采用 strap-only，PB6/PB7 可以留作调试或其他用途。

PB1 控制 RESET_N 时，应确认：
- 复位脚有效电平；
- 上电时序；
- Hub 复位释放时间；
- MCU 未启动时 Hub 的默认状态；
- 是否需要外部上拉/下拉。

## 9.3 供电架构与端口分配（V1 冻结）

### 9.3.1 供电路径

```text
上行 USB-C VBUS 5 V
    ├── LDO → 3V3 → USB2514B、CH32F203、CH32V307(DAP)、CH343P
    │                （Port1～Port3 板载设备由 3V3 直接供电，不经端口开关）
    └── 5 V 端口电源开关 ×1 → Port4 下行 VBUS（目标板 USB-C）
```

- Hub 为**总线供电（bus-powered）**。3.3 V 虽由板上 LDO 产生，但能量仍来自上行 VBUS，不构成自供电。
- Port1～Port3 为板载固定负载，不吃 5 V 端口电，**不需要端口功率开关**；仅 Port4 需要 1 路 5 V 开关。
- 上行连接器、线缆、LDO 输入、Port4 电源开关与保护器件按整机峰值电流选型，不能按单个下行口 500 mA 估算。

### 9.3.2 配置选择：`CFG_SEL[1:0] = 10`

| 引脚 | 网络 | 电平 | 说明 |
|---|---|---|---|
| Pin 25 `CFG_SEL1` | `HUB_CFG_SEL1` | 1 | 与 `CFG_SEL0=0` 组成 10 |
| Pin 24 `CFG_SEL0` | `HUB_CFG_SEL0` | 0 | 内部默认配置 + 总线供电 override |

依据 USB2514B 手册 Table 5.1（p.26）：`10` = Default configuration with the following overrides: Bus-powered operation。

- Table 5.1 对 `10` 只标注"在默认配置基础上改为总线供电"，未逐项列出 strap 与电源策略是否沿用。本版按"strap 仍启用、独立端口供电、独立过流检测"设计，此推断**必须由首板回读确认**，不作为已冻结事实。
- 首板必须回读寄存器 `06h` bit7（`SELF_BUS_PWR`）确认总线供电已生效，并回读 `07h` 确认实际电源控制与过流策略，不以配置引脚电平推断。
- 采用 strap 配置后，PB6/PB7 不再是 USB2514B 的必需 I²C 连接；本版这两个脚已改作 USBFS，不再用于 I²C 或调试。若后续改用 SMBus/I²C EEPROM，需另选 I²C2（PB10/PB11）。

### 9.3.3 端口分配与 `NON_REM` 绑带

| Hub 端口 | 连接对象 | 供电来源 | 可拔插 | `NON_REM` |
|---|---|---|---|---|
| Port1 | CH32V307 DAP | 3V3（LDO，常供） | 否（板载焊接） | 1 |
| Port2 | CH32F203C8T6 USB FS | 3V3（LDO，常供） | 否（板载焊接） | 1 |
| Port3 | CH343P | 3V3（LDO，常供） | 否（板载焊接） | 1 |
| Port4 | 目标板 USB-C | 5V 经端口开关 | 是 | 0 |

`NON_REM[1:0] = 11` → Port1～Port3 为非可拔除设备，Hub 自动声明为 compound device（p.20 引脚说明、p.32 寄存器 `09h`）。

| 引脚 | 网络 | 接法 |
|---|---|---|
| Pin 22 `NON_REM1` | `HUB_NON_REM1` | 100 kΩ 上拉到 3V3（手册范围 47～100 kΩ） |
| Pin 28 `NON_REM0 / SUSP_IND / LOCAL_PWR` | `HUB_NON_REM0` | 100 kΩ 上拉到 3V3（手册范围 47～100 kΩ） |

- Pin 22/28 属 I/O 绑带脚，复位释放后可能转为输出驱动，**不得直接短接 3V3 或 GND**，必须经电阻。
- 本版不使用 Pin 28 的状态 LED，只保留绑带上拉，避免 LED 限流与 47～100 kΩ 绑带值冲突。
- Pin 28 兼具 `LOCAL_PWR` 功能，仅在动态电源切换（寄存器 `07h` bit7）启用时才作为输入采样；本版总线供电固定，不启用该功能。

### 9.3.4 下行端口供电与过流

| Port | Hub 引脚 | 网络 | 连接 |
|---|---|---|---|
| Port1 | Pin 12 `PRTPWR1` / Pin 13 `OCS_N1` | `HUB_PRTPWR1` / `HUB_OCS_N1` | **悬空**（各留测试焊盘） |
| Port2 | Pin 16 `PRTPWR2` / Pin 17 `OCS_N2` | `HUB_PRTPWR2` / `HUB_OCS_N2` | **悬空**（各留测试焊盘） |
| Port3 | Pin 18 `PRTPWR3` / Pin 19 `OCS_N3` | `HUB_PRTPWR3` / `HUB_OCS_N3` | **悬空**（各留测试焊盘） |
| Port4 | Pin 20 `PRTPWR4` / Pin 21 `OCS_N4` | `HUB_PRTPWR4` / `HUB_OCS_N4` | 接 5 V 端口开关 `EN` / `FAULT#` |

- Port1～Port3 由 3V3 常供，无 5 V 端口可切，**不装功率开关**，`PRTPWR1..3` 与 `OCS_N1..3` 悬空即可，不影响 Hub 枚举与端口状态报告。
- `PRTPWR1..3` 兼作 `BC_EN1..3`，内部下拉，复位采样为 0，即“不启用充电”，符合本版设计。
- **Port1～Port3 无端口级过流保护**，保护责任由 3.3 V LDO 的限流/短路保护承担。负载为不可热插拔的板载设备，可接受；但不得对外宣称这三路具备 USB 端口过流保护。
- `PRTPWRx` 是 12 mA 逻辑输出，**不是 5 V 电源输出**。
- Port4 的 `OCS_N4` 必须接实际开关的低有效 `FAULT# / OC#`；悬空虽不报过流，但不构成保护。
- 下行 USB-C 口 VBUS 不得反灌回板上 5 V 或上行 VBUS。
- `BC_EN4` 本版不启用；若后续启用，需同时核算 1.5 A 端口能力（手册 p.24～25）。
- 可选：`PRTPWR1..3` 是 3.3 V 逻辑电平，可接到对应设备的 GPIO（如 CH32V307 的 `OTG_FS_VBUS` PA9）作为“端口已上电”指示，不需要功率器件。是否使用由各设备固件决定。

#### Port4 供电预算（估算，待首板实测）

| 负载 | 3.3 V 电流 typ / max | 依据 |
|---|---:|---|
| USB2514B（4 口 HS 配置） | 145 / 155 mA | 手册 p.52 表 6.4：80 mA + 3×25 mA |
| CH32F203C8T6 @144 MHz | 15 / 20 mA | 数据手册表 4-6（全外设 14.76 mA） |
| CH32V307 @144 MHz | 22 / 30 mA | 数据手册运行电流表（全外设 22.4 mA） |
| CH343P（VIO，3.3 V 侧） | 0 / 10 mA | 手册 6.2：IVIO max 10 mA |
| LED / 上拉 / 漏电 | 5 mA | 估算 |
| **3.3 V 合计** | **187 / 220 mA** | |
| LDO 自身静态 | 5 mA | |
| CH343P（VDD5，5 V 侧） | — / 15 mA | 手册 6.2：IVDD max 15 mA |

- 线性 LDO 输入电流 ≈ 输出电流，故 **5 V 侧最大需求约 220 mA（3.3 V 负载）+ 15 mA（CH343P VDD5）≈ 235 mA**。
- 上行 VBUS 500 mA（USB 2.0 枚举后）− 235 mA ≈ **265 mA** 可供 Port4，取 200 mA 后仍余约 65 mA。
- **Port4 设计预算取 200 mA**；5 V 开关限流设 **300 mA**，覆盖插拔/线缆瞬态且不触碰整机 500 mA 上限。
- CC 仍用 56 kΩ Rp 广播默认档（500 mA/900 mA）；**目标板应按 ≤200 mA 设计**，不能按 500 mA 满额取电。
- **未枚举阶段整机须 ≤100 mA**：Hub 未配置约 45～50 mA，三路 MCU 必须在枚举前保持低功耗或复位，不得全速运行。
- LDO 耗散：220 mA × (5 − 3.3) V ≈ **0.37 W**，SOT-23 封装不适用；应选 SOT-89/DFN 或改用 Buck。


### 9.3.5 上行 VBUS 检测

Pin 27 `VBUS_DET`：上行 VBUS 经 `100 kΩ / 100 kΩ` 2:1 分压接入（p.19、p.44）。

- 检测对象是**上行连接器一侧的 VBUS**，不能接板上常供 5 V 网络。
- 无 VDD33 供电能力时不得反接；分压节点仅作高阻检测输入。

### 9.3.6 投产前待核算项

- [ ] 建立"端口—设备—供电来源—开关—过流检测—典型/峰值电流"表。
- [ ] **5 V 预算**：3.3 V 侧折算约 235 mA（max）+ Port4 200 mA ≈ 435 mA，低于 USB 2.0 枚举后 500 mA；余量约 65 mA。
- [ ] **未枚举电流**：整机 ≤100 mA；实测 Hub 复位/枚举前静态电流，必要时让三路 MCU 保持复位或低功耗。
- [ ] **3.3 V 预算**：LDO 额定 ≥400 mA；CH343P 实际电流按其手册替换估算值后复核。
- [ ] LDO 压差、功耗与结温：VBUS 最低 4.75 V 时仍 ≥3.0 V；230 mA 下耗散约 0.39 W，封装热阻需核算。
- [ ] LDO 具备限流/短路保护，限流点高于 3V3 峰值、低于上游 5 V 器件承受能力（Port1～3 的过流防线）。
- [ ] Port4 5 V 开关限流 300 mA，且目标板实测电流 ≤200 mA。
- [ ] 总线供电总电流超限时的处置方案（限制 Port4、增加外部供电或改自供电）已明确。

## 9.4 Port1：CH32V307 DAP 最小系统

DAP 接 Hub Port1，同时承担两项功能：

1. 自身作为 USB Device 接入 Hub，向电脑提供调试器；
2. 通过 `PB0/PB1` 向 Port4 上的目标板输出 SWD，作 DAPLink 使用。

### 9.4.1 器件

| 位号 | 器件 | 说明 |
|---|---|---|
| U6 | CH32V307RCT6（LQFP64） | DAP 主控 |
| X2 | 8 MHz 石英晶体 | HSE；已按 USBHS 精度要求更换 |
| C29～C34 | 去耦电容 | 3V3 |
| C37/C8 | NRST 滤波 | 100 nF 到 GND |
| R21 | NRST 上拉 | 10 kΩ 到 3V3 |
| SW3 | 复位按键 | 到 GND |
| R18/R19 | BOOT0/BOOT1 下拉 | 10 kΩ 到 GND |
| U12 | 1×4 SWD 烧录排针 | 5V / GND / SWCLK / SWDIO |

### 9.4.2 电源与地

| 网络 | 引脚 |
|---|---|
| `3V3` | pin 1 (VBAT)、19、32、48、64 |
| `3V3_A` | pin 13 (VDDA) |
| `GND` | pin 12、18、31、47、63 |

- 电流：144 MHz 全外设约 **22.4 mA**，预算按 30 mA。
- CH32V307 与 CH32F203 同为 LQFP64，电源脚布局相同；**建库仍须按 `CH32V307DS0.PDF` 逐脚核对**，不得直接套用 CH32F203 符号。

### 9.4.3 时钟与复位

- HSE：**8 MHz 石英晶体**（USBHS 要求 ±500 ppm，陶瓷谐振器不满足，已更换）；负载电容按晶体 CL 计算。
- `DAP_NRST`：R21 10 kΩ 上拉到 3V3，C37/C8 100 nF 到 GND，SW3 复位按键，接 pin 7。
- **USBHS 需要 60 MHz 时钟**，由 USBHS PLL 从 8 MHz HSE 产生，属固件配置；硬件只提供 8 MHz 基准。

### 9.4.4 启动配置

| 引脚 | 网络 | 处理 |
|---|---|---|
| BOOT0 (pin 60) | `DAP_BOOT0` | R18 下拉到 GND |
| BOOT1/PB2 (pin 28) | `DAP_BOOT1` | R19 下拉到 GND |

默认从用户 Flash 启动；如后续需要串口/USB 下载，再评估 BOOT0 跳线。

### 9.4.5 USB 连接

| CH32V307 | 功能 | 连接 |
|---|---|---|
| PB6 (pin 58) | `USBHS_DM` | `USB_DN1_DM` → Hub Port1 D− |
| PB7 (pin 59) | `USBHS_DP` | `USB_DN1_DP` → Hub Port1 D+ |

- 这里用的是 **USBHS（480 Mbps，内置 PHY）**，不是 `OTG_FS`（PA11/PA12）。与 Hub 的 HS 下行口匹配。
- DAPLink 固件选择 **USBHS** 路径（CherryUSB `usb_dc_usbhs.c`），不使用 PA11/PA12 的 USBFS。
- UD+/UD− 不串电阻，芯片已内置终端与上拉。
- `PA9 (OTG_FS_VBUS)` 属 OTG_FS 功能，本设计不使用 OTG_FS，故不接；USBHS 不依赖该脚。

### 9.4.6 DAP 自身 SWD 烧录口

采用与主控一致的 **1×4、2.54 mm 排针**，脚序见 §4.2，并与现有 DAP 页原理图一致：

| 脚序 | 信号 | CH32V307 |
|---:|---|---|
| 1 | `USB_UP_VBUS_5V` | 上行 VBUS 5 V |
| 2 | `GND` | GND |
| 3 | `DAP_SWCLK` | PA14（pin 49） |
| 4 | `DAP_SWDIO` | PA13（pin 46） |

- 1×4 不含 NRST；需要硬件复位时另留 `DAP_NRST` 测试点。
- 该排针已在现有 DAP 页放置（原理图坐标约 x=680, y=435），脚序与主控排针一致。
- **电平警告**：pin 1 为 5 V，不是 3V3；接线前核对丝印。

### 9.4.7 目标 SWD 输出（DAPLink）

| CH32V307 | 网络 | 输出端连接 |
|---|---|---|
| PB0 (pin 26) | `TARGET_SWDIO` | Port4 J5 pin 6（SBU1）；同时接接口页 2×3 排针 pin 4 |
| PB1 (pin 27) | `TARGET_SWCLK` | Port4 J5 pin 14（SBU2）；同时接接口页 2×3 排针 pin 5 |
| PA15 (pin 50) | `TARGET_NRST` | 接口页 2×3 排针 pin 3（与 `GND`/`3V3`/`VBUS` 同排针） |

- **NRST 不能走 Port4**：USB-C 16P 的 VBUS/GND/D±/CC/SBU 已全部占用，没有空脚；本版改由接口页 2×3 排针引出。
- 现有接口页 2×3 排针定义：pin1=`USB_UP_VBUS_5V`、pin2=`3V3`、pin3=`TARGET_NRST`、pin4=`TARGET_SWDIO`、pin5=`TARGET_SWCLK`、pin6=`GND`。
- DAP 侧 `TARGET_NRST` 建议配置为**开漏输出**，目标侧 NRST 上拉（CH32 内部已有）；DAP 侧可加 10 kΩ 上拉到 3V3，避免目标未上电时线浮空。
- **PA15 默认是 JTDI**：DAP 固件必须把 `AFIO` 的 SWJ 配置设为“关闭 JTAG-DP、保留 SW-DP”，PA15 才能作 GPIO 输出；否则它一直是 JTAG 数据输入，`TARGET_NRST` 无效。DAP 自身只用 SWD（PA13/PA14），关闭 JTAG 不影响烧录/调试。
- 全双工/SWD 之外的 `VTref`、`SWO`、`3V3` 输出本版**不引出**。
- Port4 的 SBU1/SBU2 被复用为 SWD，属本项目自定义用法，不是 USB 2.0 标准信号。
- **目标板必须在 SBU1/SBU2 引出 SWDIO/SWCLK，并与 GND 共地**；丝印和接口文档要注明。
- **线缆限制**：USB-C 线必须包含 SBU 线。只有 VBUS/GND/D± 的简易充电线无法传 SWD。
- SWD 电平为 3.3 V；目标板若是其他电平，需电平转换。
- 目标侧建议串小阻值电阻并预留 ESD/焊盘，具体按调试稳定性评估。

### 9.4.8 DAPLink 固件

- 来源：`prosper00/CH32V305-DAPLink-HS`（WCH-LinkE 替代固件，USB HS，CherryUSB + CherryDAP）。
- 工程：`Xhub`，CLion CMake 工程。
- 工具链：MRS 自带 `riscv-wch-elf-gcc` 12.2.0。
- 构建：`cmake -S . -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build`。
- 已验证：交叉编译通过（含主控功能），`FLASH 57404 B / 256 KB`、`RAM 36156 B / 64 KB`。

已做的移植：

| 项目 | 修改 |
|---|---|
| `User/DAP_config.h` | `PIN_CLK=PB1`、`PIN_DIO=PB0`、`PIN_nRESET=PA15`；`DAP_JTAG=0`；`CPU_CLOCK=96 MHz` |
| `LD/Link.ld` | 改为 CH32V307 的 256 KB Flash / 64 KB RAM |
| `User/main.c` | 保留 SWD（`AFIO->PCFR1` 的 SWJ_CFG=010），释放 PA15 作 NRST；移除原板的电源使能、IAP 检测 |
| USB | USBHS（PB6/PB7），CherryUSB `usb_dc_usbhs.c` |
| 状态 LED | 本板无 DAP 状态灯，`LED_CONNECTED_OUT` 置空 |

注意事项：

- **VTref 不引出，SWD 固定 3.3 V**；目标板若为 1.8 V/5 V 电平，需外加电平转换。
- 固件默认 VID/PID 为 CMSIS-DAP 标准 `0x0D28/0x0204`，可按需修改。
- 未实板验证：CMSIS-DAP 枚举、读目标 IDCODE、通过 Port4 烧录目标板。
- 目标侧 SBU/排针引出形式与 NRST 焊盘位置仍需按接口页确认。

## 9.5 Port3：CH343P USB 转串口

### 9.5.1 供电（5 V 方案）

| 引脚 | 网络 | 说明 |
|---|---|---|
| 3 `VDD5` | `USB_UP_VBUS_5V` | 5 V 输入 |
| 6 `V3` | `UART_V3` + C21 0.1 µF | 内部 3.3 V 输出，仅退耦 |
| 1 `VIO` | `3V3` | 串口 I/O 电源 |
| 9 `VBUS` | `USB_UP_VBUS_5V` | USB 电源检测，**必须接** |
| 2 `GND` + 17（底板 EP） | `GND` | 底板必须接地 |

- 依据手册 5.2：`VDD5 > 3.6 V` 时，`V3` **只接退耦电容，不与 VDD5 相连**；只有 `VDD5 < 3.6 V` 时才把 `V3` 与 `VDD5` 短接。
- 电流：`IVDD` 最大 **15 mA**（5 V 侧），`IVIO` 最大 **10 mA**（3.3 V 侧），挂起约 0.16 mA。
- `VBUS` 内置下拉，检测到失电会自动关闭 USB 并睡眠；不能悬空。

### 9.5.2 USB

| CH343P | 连接 |
|---|---|
| UD+ (pin 7) | `USB_DN3_DP` → Hub Port3 D+ |
| UD− (pin 8) | `USB_DN3_DM` → Hub Port3 D− |

- 手册明确：UD+/UD− **不能串接电阻**，否则影响信号质量；芯片已内置 USB 上拉与终端。
- 无需外部晶振，内置时钟与上电复位。

### 9.5.3 串口与 MODEM 信号

| 引脚 | 网络 | 说明 |
|---|---|---|
| 4 `TXD` | `UART_TXD` | 空闲高 |
| 5 `RXD` | `UART_RXD` | 内置上拉 |
| 15 `CTS` / 13 `RTS` | `UART_CTS` / `UART_RTS` | 硬件流控可选；接口页 2×3 排针引出 |
| 14 `DSR` / 11 `DCD` / 16 `RI` | — | 本版不引出；芯片侧按悬空/NC 处理 |
| 12 `DTR` | — | 本版不引出；保持普通输出/NC，不加下拉 |
| 10 `ACT#` | `UART_ACT_N` | 低有效，可驱动 LED |

- **本版接口页 2×3 排针只引出**：pin1=`GND`、pin2=`UART_CTS`、pin3=`UART_RTS`、pin4=`UART_TXD`、pin5=`UART_RXD`、pin6=`GND`；DSR/DCD/RI/DTR 不引出，芯片侧按悬空/NC 处理。
- **DTR / 全双工冻结**：上电/复位期间若检测到约 4.7 kΩ 下拉，CH343P 会进入半双工并把该脚切换为 `TNOW`。本版**只用全双工**，`DTR` 不引出、不加下拉。将来若要改半双工/RS485，才加 4.7 kΩ 下拉并同步改串口模式，不能只加电阻。
- **DSR / RI / DCD 是输入，低有效**，由外部设备驱动、主机应用读取（对应 16550 兼容的 MSR 位）。它们**不是自动流控信号**；自动流控只用 CTS/RTS。本版不引出，芯片侧悬空/NC（内部上拉，读为无效高电平）。
- 若要实际使用 DSR/RI：外部驱动电平必须在 `VIO` 域（本板 3.3 V），低有效；输入耐压不超过 `VIO + 0.5 V`。主机侧用 `GetCommModemStatus`（Windows，`MS_DSR_ON` / `MS_RING_ON`）或 `TIOCMGET`（Linux，`TIOCM_DSR` / `TIOCM_RNG`）读取，不参与数据通路。
- `ACT#` 驱动 LED 时串限流电阻到 `VIO`，低电平点亮。

### 9.5.4 设计注意

- `VIO` 对外供电能力有限（最大 10 mA），不要把串口侧负载都挂到 `VIO`。
- 手册 7.1 建议 `VBUS` 加 5.5 V 过压保护，或把输入电容加大到 10 µF。
- CH343P 内置 EEPROM，可用官方工具配置 VID/PID/最大电流/字符串；量产前需固定。
- 去耦电容尽量靠近引脚，UD± 贴近平行走线并两侧铺地。

---

# 10. DMA 分配

## 10.1 DMA 架构

CH32F203_D8 高容量系列：
- DMA1：CH1～CH7。
- DMA2：CH1～CH11。
- DMA 通道采用多个外设请求复用方式，不是每个外设独占一条通道。

## 10.2 本项目固定分配

| DMA 控制器 | 通道 | 外设请求 | 方向 | 模式 | 优先级 |
|---|---:|---|---|---|---|
| DMA1 | CH6 | USART2_RX | 外设→内存 | Circular | Very High |
| DMA1 | CH7 | USART2_TX | 内存→外设 | Normal | High |

CH32F20x_D6 的 DMA1 映射中：
- CH6 包含 USART2_RX、I2C1_TX、TIM1_CH3、TIM3_CH1/TRIG 等请求。
- CH7 包含 USART2_TX、I2C1_RX、TIM2_CH2/CH4、TIM4_UP 等请求。

因此本项目将 USART2_RX/TX 固定到 DMA1_CH6/CH7 后，不要再把 I2C1_TX/RX 同时安排为需要并发 DMA 的任务。Hub 的 I²C 配置量很小，建议使用中断或阻塞式 I²C，不使用 DMA。

## 10.3 DMA1 资源表

| 通道 | 请求源（主要） | 项目分配 |
|---:|---|---|
| CH1 | ADC1、TIM2_CH3、TIM4_CH1 | 预留 |
| CH2 | SPI1_RX、USART3_TX、TIM1_CH1、TIM2_UP、TIM3_CH3 | 预留 |
| CH3 | SPI1_TX、USART3_RX、TIM1_CH2、TIM3_CH4/UP | 预留 |
| CH4 | SPI/I2S2_RX、USART1_TX、I2C2_TX、TIM1_TRIG/COM/CH4、TIM4_CH2 | 预留 |
| CH5 | SPI/I2S2_TX、USART1_RX、I2C2_RX、TIM1_UP、TIM2_CH1、TIM4_CH3 | 预留 |
| CH6 | USART2_RX、I2C1_TX、TIM1_CH3、TIM3_CH1/TRIG | USART2_RX |
| CH7 | USART2_TX、I2C1_RX、TIM2_CH2/CH4、TIM4_UP | USART2_TX |

## 10.4 DMA 资源说明

CH32F203C8T6 只有 **1 组 DMA（DMA1，8 通道）**，没有 DMA2。USART2_RX/TX 固定占用 CH6/CH7 后，剩余 CH1～CH5、CH8 供 ADC/SPI/定时器等使用。

建议：
- 不把 I²C1 安排为需要并发 DMA 的任务（与 USART2 的 CH6/CH7 冲突）；Hub 配置量小，用中断或阻塞式 I²C 即可。
- 后续若加入高速 SPI/UART，先按 C8T6 数据手册的 DMA1 请求映射核对通道复用。

---

# 11. 时钟树建议

## 11.1 目标配置

| 时钟 | 目标值 | 用途 |
|---|---:|---|
| HSE | 8 MHz（候选） | 外部参考时钟 |
| PLLCLK | 144 MHz | 系统主时钟来源 |
| SYSCLK | 144 MHz | CPU |
| HCLK | 144 MHz | AHB/DMA |
| PCLK1 | 72 MHz | USART2、CAN、I²C 等 APB1 外设 |
| PCLK2 | 144 MHz | APB2 外设 |
| USBCLK | 48 MHz | USB FS Device |

该时钟树的关键算式：
- PLL：8 MHz × 18 = 144 MHz。
- USB：144 MHz / 3 = 48 MHz。
- USART2：72 MHz / 18 = 4 Mbps（需核实 BRR 公式）。

## 11.2 上电初始化顺序

1. 上电后使用内部时钟启动。
2. 配置 Flash 等待周期/访问参数。
3. 启动 HSE，等待稳定。
4. 配置 PLL 输入、倍频和分频。
5. 启动 PLL，等待锁定。
6. 切换 SYSCLK 至 PLL。
7. 配置 AHB/APB 分频。
8. 配置 USB 48 MHz 分频。
9. 开启 GPIO、AFIO、DMA、USART、CAN、USB 时钟。
10. 最后初始化外设。

具体寄存器顺序和等待标志应直接参考 CH32F20x EVT 与对应版本参考手册，不要照抄其他系列的 RCC 代码。

---

# 12. 固件初始化架构建议

推荐主控固件分层：

```text
firmware/
├── bsp/
│   ├── bsp_clock.c/.h
│   ├── bsp_gpio.c/.h
│   ├── bsp_usb.c/.h
│   ├── bsp_can.c/.h
│   ├── bsp_rs485.c/.h
│   ├── bsp_dma.c/.h
│   └── bsp_i2c.c/.h
├── drivers/
│   ├── usb_device/
│   ├── can/
│   ├── rs485/
│   └── hub/
├── protocol/
│   ├── usb_protocol/
│   ├── can_protocol/
│   └── rs485_protocol/
└── app/
    ├── app_main.c
    ├── app_hub.c
    ├── app_status.c
    └── app_command.c
```

初始化建议：

```text
SystemInit
  ├── clock_init
  ├── gpio_safe_init
  ├── dma_init
  ├── rs485_init
  ├── can_init
  ├── hub_control_init
  ├── usb_device_init
  └── app_init
```

注意事项：
- `gpio_safe_init` 必须先把 RS485 DE 设置为接收态，再初始化 USART。
- CAN 初始化前设置 CAN1 重映射。
- USB 初始化前保证 48 MHz 时钟正确。
- Hub 复位释放时序应在 USB Device 启动流程中统一管理。
- ISR 只做必要的数据搬运和状态更新。
- USB/RS485/CAN 的协议解析尽量放在主循环或任务上下文。

---

# 13. 首板验证计划

## 13.1 最小系统

- [ ] 3.3V 电源稳定，VDD/VIO/VDDA 无异常。
- [ ] NRST 上电波形正确。
- [ ] BOOT0 默认电平正确。
- [ ] SWD 可稳定连接、擦写、复位。
- [ ] HSE 起振，SYSCLK 实测/寄存器确认 144 MHz。
- [ ] 无外部 32.768 kHz 晶振时，主系统正常工作。

## 13.2 USB

- [ ] USBD 48 MHz 时钟正确。
- [ ] 直连 Hub Port2 可枚举。
- [ ] Hub 冷启动可枚举。
- [ ] MCU 单独复位后可重新枚举。
- [ ] Hub 复位后所有下行设备恢复。
- [ ] 电脑休眠/唤醒、热插拔测试通过。
- [ ] 主机枚举结果包含 4 个下行设备，Port1～3 报告为 compound device（内置、不可拔除）。
- [ ] Port4 插入/拔出目标板可正常枚举与断开，VBUS 随端口开关通断。
- [ ] 回读 Hub 寄存器 `06h`/`07h`，确认总线供电位与端口供电/过流策略符合预期。
- [ ] Port4 过流触发后 `PRTPWR4` 关闭，移除故障后可恢复（或按手册需 RESET_N 复位）。

## 13.3 CAN

- [ ] AFIO CAN1_RM 设置为 `10b`。
- [ ] PB8/PB9 信号方向正确。
- [ ] CAN 经典帧收发正常。
- [ ] 终端电阻配置正确。
- [ ] Bus-Off 与错误计数处理正常。
- [ ] 与其他 CAN 节点进行长时间压力测试。

## 13.4 RS485

- [ ] 低波特率收发正常。
- [ ] 1 Mbps、2 Mbps、4 Mbps 分档测试。
- [ ] 4 Mbps 连续 PRBS/固定数据误码测试。
- [ ] DMA Circular RX 无丢包。
- [ ] IDLE/帧边界处理无重复或遗漏。
- [ ] DMA TC 与 USART TC 时序正确。
- [ ] DE 方向切换无首字节/末字节截断。
- [ ] 不同线长、节点数、终端配置均测试。

---

# 14. 原理图网络命名建议

| 网络名 | 含义 |
|---|---|
| `MCU_3V3` | MCU VDD 电源 |
| `MCU_3V3_IO` | C8T6 无独立 VIO，与 `MCU_3V3` 同网；保留名称仅作兼容 |
| `MCU_3V3_A` | MCU VDDA 滤波电源 |
| `MCU_GND` | MCU 数字地 |
| `MCU_HSE_IN` | HSE 输入 |
| `MCU_HSE_OUT` | HSE 输出 |
| `MCU_NRST` | MCU 复位 |
| `MCU_BOOT0` | 启动配置 |
| `MCU_SWDIO` | SWDIO |
| `MCU_SWCLK` | SWCLK |
| `USBFS_DM` | USB D−（PB6） |
| `USBFS_DP` | USB D+（PB7） |
| `MCU_CAN_TX` | CAN 控制器 TX |
| `MCU_CAN_RX` | CAN 控制器 RX |
| `MCU_RS485_TX` | RS485 UART TX |
| `MCU_RS485_RX` | RS485 UART RX |
| `MCU_RS485_DE` | RS485 方向控制 |
| `MCU_HUB_RESET_N` | Hub 复位 |
| `MCU_HUB_SCL` | Hub 配置时钟 |
| `MCU_HUB_SDA` | Hub 配置数据 |
| `MCU_LED_STATUS` | 主控状态 LED |
| `USB_UP_VBUS_5V` | 上行 USB-C VBUS 5 V 输入 |
| `HUB_3V3` | USB2514B 逻辑电源（LDO 输出） |
| `HUB_VBUS_DET` | Hub 上行 VBUS 检测（分压点） |
| `HUB_CFG_SEL0` | Hub 配置选择低位（Pin 24） |
| `HUB_CFG_SEL1` | Hub 配置选择高位（Pin 25） |
| `HUB_NON_REM0` | Hub 不可拔除端口绑带低位（Pin 28） |
| `HUB_NON_REM1` | Hub 不可拔除端口绑带高位（Pin 22） |
| `HUB_PRTPWR1..3` | Hub Port1～3 电源使能（悬空/测试点） |
| `HUB_OCS_N1..3` | Hub Port1～3 过流检测（悬空） |
| `HUB_PRTPWR4` | Hub Port4 电源开关使能 |
| `HUB_OCS_N4` | Hub Port4 过流检测（低有效） |
| `HUB_PORT4_VBUS` | Port4 下行 5 V 输出 |

> 命名一致性：C8T6 的 VDD 与 VIO 共用，`MCU_3V3_IO` 应与 `MCU_3V3` 合并为同一网络，不要画成两个独立电源。`MCU_3V3`、`HUB_3V3` 若来自同一 LDO，也要用单一主网络名或 net tie 明确连接，否则 ERC 会判为互不相连。

---

# 15. 投板前必须完成的检查

## 15.1 芯片和封装

- [ ] BOM 料号确认为 CH32F203C8T6（LQFP48）。
- [ ] 封装为 LQFP48，非 LQFP64。
- [ ] EDA 符号与封装焊盘编号逐脚匹配。
- [ ] 所有 VDD、VIO、VSS、VDDA、VSSA、VBAT 脚逐一核对。
- [ ] 确认芯片实际订货版本、批次和对应数据手册。

## 15.2 复用与引脚

- [ ] **改图后**：PA11/PA12 作主控 USBFS（→ Hub Port2），PB6/PB7 归 DAP 的 USBHS（→ Hub Port1）。
- [ ] CAN1 重映射到 PB8/PB9。
- [ ] I2C1 若使用，采用 PB6/PB7 默认映射（改图后 PB6/PB7 已被 DAP USBHS 占用，须另选）。
- [ ] USART2 使用 PA2/PA3 默认映射。
- [ ] **改图后**：RS485 DE = PB12（旧方案 PB0）。
- [ ] PA13/PA14 保留 SWD。
- [ ] BOOT0/BOOT1 默认状态正确。
- [ ] 不存在 PB8/PB9 同时被 CAN 与 I2C1 使用的情况。

## 15.3 时钟和 DMA

- [ ] HSE、PLL、SYSCLK 配置符合数据手册。
- [ ] USBCLK = 48 MHz。
- [ ] PCLK1 = 72 MHz 的配置合法。
- [ ] USART2 4 Mbps 的 BRR 计算及实际误差确认。
- [ ] USART2_RX = DMA1_CH6。
- [ ] USART2_TX = DMA1_CH7。
- [ ] I2C1 不与 DMA1_CH6/CH7 争用 DMA。
- [ ] USB Device 驱动来自适配 CH32F203 的 WCH EVT 示例。

## 15.4 外围接口

- [ ] USB2514B 配置模式、上电时序和 RESET_N 极性确认。
- [ ] USB2514B `CFG_SEL[1:0]=10` 的实际电平在 `RESET_N` 释放沿稳定，且经绑定电阻而非硬接电源/地。
- [ ] USB2514B `NON_REM[1:0]=11`（Port1～3 板载、Port4 可拔插），Pin 22/Pin 28 均经 100 kΩ 上拉。
- [ ] USB2514B `VBUS_DET` 取自上行 VBUS 的 100 kΩ/100 kΩ 分压点，不是板上 5 V。
- [ ] USB2514B 仅 Port4 装 5 V 端口开关：`PRTPWR4` 接 `EN`、`OCS_N4` 接 `FAULT#`。
- [ ] `PRTPWR1..3` 与 `OCS_N1..3` 悬空并保留测试焊盘；确认不影响枚举，且 LDO 限流保护覆盖这三路负载。
- [ ] 下行 USB-C 口 VBUS 无反向灌入路径。
- [ ] **上行 Type-C 的 CC1/CC2 各接 5.1 kΩ Rd 下拉到 GND（Sink 角色）**——缺失会导致 C-to-C 线缆整板不上电。
- [ ] **Port4 的 CC1/CC2 各接 56 kΩ Rp 上拉到 Port4 VBUS（Source 角色）**——值需与广播电流一致，不能用 5.1 kΩ。
- [ ] Port4 5 V 开关限流设为 300 mA，并确认目标板实测电流不超过 200 mA。
- [ ] 上行 VBUS 与 Port4 VBUS 均有 ESD/浪涌保护，器件选型按 USB 2.0 HS 的低电容要求。
- [ ] Hub 端口级"设备—开关—过流—电流"表完成，整机 5 V/3.3 V 峰值预算通过。
- [ ] TCAN1042 的 VCC/VIO/逻辑电平/模式脚确认。
- [ ] THVD1450 的电源、DE、/RE、A/B 保护确认。
- [ ] USB、CAN、RS485 的 ESD/TVS 选型和布局确认。
- [ ] 5V/3.3V 输出功耗预算通过。
- [ ] USB-C VBUS 防反灌和限流方案通过。

---

# 16. 参考资料与设计依据

1. WCH CH32F203 官方产品页：  
   https://www.wch.cn/products/CH32F203.html

2. WCH CH32F205_207_203（大容量）数据手册：  
   https://www.wch.cn/downloads/CH32F207DS0_PDF.html

3. WCH CH32FV2x_V3x 系列参考手册：  
   https://www.wch.cn/downloads/CH32FV2x_V3xRM_PDF.html

4. WCH CH32F20x EVT 评估例程：  
   可从 CH32F203 官方产品页“开发资料”入口下载。

5. CAN1 重映射表：参考手册第 10 章 AFIO 复用功能重映射，CAN1 默认 PA11/PA12，重映射 PB8/PB9。

6. USART2 引脚表：参考手册第 10 章 USART2 复用功能重映射，默认 PA2/PA3。

7. DMA1 请求映射：参考手册 DMA 章节，USART2_RX 对应 DMA1 Channel 6，USART2_TX 对应 DMA1 Channel 7。

---

# 17. 本版设计冻结结论

本项目采用以下配置作为 X Hub V1 原理图基线：

| 功能 | 冻结配置 |
|---|---|
| USB | PB6/PB7 USBFS，USB FS Device（LQFP48：42/43） |
| CAN | PB8/PB9，CAN1 重映射 `10b` |
| RS485 | USART2 PA2/PA3，最高目标 4 Mbps |
| RS485 DE | PB0 |
| Hub RESET | PB1 |
| Hub 配置 | strap-only，`CFG_SEL[1:0]=10`（总线供电） |
| Hub I²C | PB6/PB7 预留，本版不接 |
| Hub 端口供电 | Port1～3 由 3V3 常供、无端口开关；Port4 经 1 路 5V 开关 |
| Hub 不可拔除端口 | `NON_REM[1:0]=11`，Pin 22/Pin 28 各 100 kΩ 上拉 |
| Port4 供电预算 | ≤200 mA，5 V 开关限流 300 mA；整机 5 V 峰值约 435 mA < 500 mA |
| 状态 LED | PA0（低电平点亮；C8T6 无 PC1） |
| DAP（Port1） | CH32V307RCT6，USBHS PB6/PB7 接 Hub Port1；PB0/PB1 → Port4 SBU1/SBU2 作 SWD；PA15 → `TARGET_NRST`（接口页 2×3 排针 pin3） |
| DAP SWD 烧录 | 1×4 2.54 mm 排针：USB_UP_VBUS_5V / GND / SWCLK / SWDIO |
| 主控 SWD | 1×4 2.54 mm 排针：USB_UP_VBUS_5V / GND / SWCLK / SWDIO（与 DAP 一致） |
| CH343P（Port3） | VDD5/VBUS=5 V，V3 仅 0.1 µF，VIO=3V3，UD± 直连 |
| SWD | PA13/PA14，1×4 排针：USB_UP_VBUS_5V / GND / SWCLK / SWDIO |
| HSE | 8 MHz 候选 |
| SYSCLK | 144 MHz 候选 |
| PCLK1 | 72 MHz 候选 |
| USBCLK | 48 MHz |
| DMA RX | DMA1_CH6 |
| DMA TX | DMA1_CH7 |
| RTC 晶振 | 不安装 |

**最终原则：先完成原理图 ERC、时钟计算和引脚冲突审查，再进入 PCB 布局；4 Mbps RS485 必须经过首板实测后才能成为量产规格。**
