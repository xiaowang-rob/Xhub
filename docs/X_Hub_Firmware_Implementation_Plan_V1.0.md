# X Hub 主控固件实现计划（V1.0）

- 适用工程：`Xhub/`（CH32V307RCT6，RISC-V，并入 DAPLink 固件）
- 当前硬件基线与固件状态：[Xhub/PROGRESS.md](../firmware/PROGRESS.md)
- 2026-12-02：双 USB、RS485、CAN 和协议代码已集成，干净 Release 构建通过。枚举、收发、SWD 和外供仍待实板验收。阶段表含早期实现记录。

> **2026-11-28 架构变更**：主控固件已从独立的 `Xhub-Core/`（CH32F203C8T6，ARM Cortex-M3）合并进
> `Xhub/`（CH32V307RCT6，RISC-V）。DAP 与主控功能在同一颗芯片上同时运行，不再需要开关切换。
> 下文保留早期方案和阶段记录。当前映射、构建及验收状态以固件进度为准。

---

## 0. MCU 选型（2026-11-28 更新）

**当前方案：主控固件并入 CH32V307RCT6，与 DAPLink 同芯片同时运行。**

原因是原 CH32F203 路线要占用独立的一颗 MCU，而 CH32V307 本身已有 USBHS（给 DAP）与 USBFS（给主控）
两路独立控制器，可以在同一颗芯片上跑两个 USB 设备角色，从而省掉一颗芯片和 Hub 的一个下行口。

| 项目 | 值 |
|---|---|
| 型号 | CH32V307RCT6 |
| 封装 | LQFP64 |
| USB | USBFS（PA11/PA12），TinyUSB `dcd_ch32_usbfs.c` |
| 编译宏 | `CH32V30x_D8C` |
| 启动文件 | `startup_ch32v30x_D8C.S` |
| 链接 | 256K Flash / 64K SRAM（`LD/Link.ld`） |
| USBFS 中断 | `USBFS_IRQn = 83`（`OTG_FS_IRQn` 别名） |
| Hub 复位 / LED | PC0 / PD2 |

同一颗 CH32V307 上还有 DAP 侧的 USBHS（PB6/PB7，`USBHS_IRQn = 85`），由 CherryUSB 驱动。
两套栈实测无符号冲突，且各用独立中断向量，因此可以共存。

**PA11/PA12 的占用变化**：CH32V307 的 PB6/PB7 已被 DAP 的 USBHS 占用，主控 USBFS 只能走 PA11/PA12。
CAN1 保持重映射到 PB8/PB9，不与 USBFS 争脚。

## 0.1 原 CH32F203 选型记录（已废弃）

> 以下为合入 CH32V307 之前的选型过程，仅作历史参考。当前代码已不适用这些宏与中断编号。

USBFS 需求导致原 CH32F203RCT6（大容量 F203）不适用：该型号只有 USBD，没有 USBFS。
当时最终选定 CH32F203C8T6（LQFP48，64K Flash / 20K SRAM，USBD + USBFS）：

| 项目 | 值 |
|---|---|
| 型号 | CH32F203C8T6 |
| 封装 | LQFP48 |
| USB | USBFS（PB6/PB7），TinyUSB `dcd_ch32_usbfs.c` |
| 编译宏 | `CH32F20x_D6` |
| 启动文件 | `startup_ch32f20x_D6.S` |
| 链接 | 64K Flash / 20K SRAM（原 `LD/CH32F203C8T6.ld`，已随 `Xhub-Core` 删除） |
| USBFS 中断 | `USBFS_IRQn = 43` |
| Hub 复位 / LED | PB1 / PA0（C8T6 无 PC0/PC1） |

F203 中小容量三选一：**C8T6**（64K/20K、4 USART、2 SPI、2 I2C、USBFS）；C6 只有 32K/10K、2 USART、1 SPI/I2C，资源不足；K8 为 32 脚，GPIO 不够。

两条路线的固件差异：

| 项目 | CH32F207 | CH32F203C8T6 |
|---|---|---|
| 编译宏 | `CH32F20x_D8C` | `CH32F20x_D6` |
| 启动文件 | `startup_ch32f20x_D8C.S` | `startup_ch32f20x_D6.S` |
| 链接 | 256K / 64K | 64K / 20K |
| USBFS 中断 | `USBFS_IRQn = 67` | `USBFS_IRQn = 43` |
| TinyUSB DCD | `dcd_ch32_usbfs.c` | `dcd_ch32_usbfs.c` |

## 1. 独立 CH32F203 固件的历史状态

| 模块 | 已实现 | 代码位置 | 限制 |
|---|---|---|---|
| 启动/时钟 | HSE 8 MHz ×18 = 144 MHz；HCLK 144、PCLK1 72、PCLK2 144 | `User/system_ch32f20x.c` | 未配置 USBCLK |
| 板级引脚 | PA2/3、PB0、PB8/9、PC0、PC13 | `User/board.c`、`board.h` | LED 引脚与硬件文档不符 |
| RS485 | USART2，DMA1_CH6 循环 RX 512 B，DMA1_CH7 阻塞 TX，DE=PB0 | `User/rs485.c` | 发送阻塞、无溢出计数 |
| CAN | CAN1 500 kbit/s，全放行过滤器，轮询收发 | `User/can_bus.c` | 无中断、无错误统计 |
| Hub 复位 | 上电拉低后释放 | `User/Main.c` | 延时为占位值 |
| USB Device | **未实现** | — | 主控无法被电脑识别 |
| 中断 | 外设中断均为默认死循环 | `User/ch32f20x_it.c` | 隐患 |
| 构建 | CMake + arm-gcc，D8 启动，RCT6 链接脚本 | `CMakeLists.txt` | 交叉编译通过，未实板验证 |

---

## 2. 阶段划分

### 阶段 0：独立主控阶段的基线记录

| # | 任务 | 验收 | 状态 |
|---|---|---|---|
| 0.1 | 状态 LED 从 PC13 改到 PC1；PC13 配置为模拟输入 | 编译通过，LED 可控 | **完成** |
| 0.2 | `SysTick_Handler` 改为毫秒计数，不再死循环 | 使能 SysTick 中断不死机 | **完成** |
| 0.3 | 补 USART2 / CAN1 / USB / DMA1_CH6-7 中断骨架 | 不再落入默认 `while(1)` | **完成** |
| 0.4 | 配置 USBFS 时钟 = PLL/3 = 48 MHz（`RCC_USBFSCLKConfig`） | 读 `RCC->CFGR0[23:22]` 为 `10` | **完成**（随路线 C 改为 USBFS） |
| 0.5 | Hub 复位时序参数化并按 USB2514B 手册确认 | 复位保持 ≥1 µs，释放后等 500 µs 再初始化 USB | **完成** |
| 0.6 | 交叉编译验证 | `cmake --build` 通过 | **完成**（text 4192 / data 40 / bss 3080） |

### 阶段 1：USB Device（TinyUSB + USBFS）

路线：主控走 **USBFS（PA11/PA12）**，由 TinyUSB `dcd_ch32_usbfs.c` 驱动；DAP 侧继续用 CherryUSB 走 USBHS（PB6/PB7），两栈共存。

| # | 任务 | 验收 | 状态 |
|---|---|---|---|
| 1.1 | 引入 TinyUSB 0.21.0，`CFG_TUSB_MCU=OPT_MCU_CH32V307`、`CFG_TUD_WCH_USBIP_USBFS=1` | 编译通过 | **完成** |
| 1.2 | USB 描述符（VID/PID、字符串、配置） | 主机显示正确 | **完成**（VID/PID 仍为占位值） |
| 1.3 | EP0 控制传输 + 1 组 Bulk IN/OUT（Vendor 类） | Bulk 回环成功 | 交叉编译通过，待实板 |
| 1.4 | `USBFS_IRQHandler`（IRQ 83）接入 `tusb_int_handler(0, true)` | 中断不落空向量 | **完成** |
| 1.5 | 与 Hub Port2 联调 | 电脑一次枚举，无反复断开 | 待实板 |

补充：TinyUSB 在 `OPT_OS_NONE` 下要求应用提供 `tusb_time_millis_api()`。本工程不能用 SysTick
（`Debug/debug.c` 的 `Delay_Us/Ms` 用 SysTick 比较器做忙等），改用 **TIM2 更新中断**产生 1 ms 时基。

### 阶段 2：Hub 管理

| # | 任务 | 验收 |
|---|---|---|
| 2.1 | 复位时序落地（t1 ≥1 µs、释放后 500 µs） | 逻辑分析仪确认 |
| 2.2 | 上电顺序：MCU → Hub 复位 → USB 初始化 | 一次枚举成功 |
| 2.3 | （可选）I²C 读 Hub 状态 | 当前硬件未接，暂缓 |

### 阶段 3：RS485

当前 USART3 使用 DMA1 CH2 发送和 CH3 接收，默认 115200 bps。4 Mbps 为实板验证目标。

| # | 任务 | 验收 |
|---|---|---|
| 3.1 | 非阻塞发送队列（环形 + DMA + TC 中断） | 主循环不被阻塞 | **完成** |
| 3.2 | RX 溢出计数与 IDLE 帧边界 | 不丢帧、可统计溢出 | 部分：溢出字段已留，IDLE 未做 |
| 3.3 | DE 时序：DMA TC → USART TC → 释放 DE | 首末字节不截断 | **完成** |
| 3.4 | 4 Mbps 实测 | 连续 PRBS 无误码 |

### 阶段 4：CAN

| # | 任务 | 验收 |
|---|---|---|
| 4.1 | 中断接收 FIFO0/1 | 不丢帧 | **完成**（FIFO0 + 32 帧队列） |
| 4.2 | 过滤器配置 API | 只放行目标 ID | **完成** |
| 4.3 | 错误计数与 Bus-Off 恢复 | 自动恢复 | **完成**（ABOM + TEC/REC 统计） |
| 4.4 | 500 k / 1 M 实板对测 | 长时压力测试通过 |

### 阶段 5：协议与应用

| # | 任务 | 状态 |
|---|---|---|
| 5.1 | 统一帧格式：USB/RS485 用 `A5 5A cmd len crc16`，CAN 用 8 字节短帧 | **完成** |
| 5.2 | 命令分发：PING / GET_STATUS / SET_LED / HUB_RESET / RS485_TX / CAN_TX / GET_STATS | **完成** |
| 5.3 | 与 DAP、CH343P 的协作逻辑（硬件文档 §1.1 未定义） | **无固件通路**：两者都是 Hub 下游 USB 设备，主控不能主动发 USB 数据；协作只能由主机侧软件完成 |
| 5.4 | 错误上报：协议/RS485/CAN 统计结构 | **完成**（日志系统未做） |

### 阶段 6：产品化

| # | 任务 |
|---|---|
| 6.1 | IWDG 看门狗 |
| 6.2 | 未枚举阶段 ≤100 mA 的软件配合 |
| 6.3 | 故障恢复与启动自检 |
| 6.4 | 实板验证清单执行 |

---

## 3. 与硬件文档的对应

| 硬件冻结项 | 固件动作 |
|---|---|
| `NON_REM[1:0]=11`、Port1～3 板载 | 无固件动作，Hub 自动声明 compound device |
| Port1～3 无端口开关 | 不控制 `PRTPWR1..3` |
| Port4 5 V 开关、`PRTPWR4`/`OCS_N4` | 固件不直接控制，由 Hub 硬件负责 |
| Hub `CFG_SEL[1:0]=10` | strap 固定，无固件动作 |
| 状态 LED = PC1 | `board.h` 已对齐 |
| DAP 目标 SWD（PA15=NRST） | 属 DAP 固件，不在本工程 |

---

## 4. 变更记录

| 日期 | 内容 |
|---|---|
| 2026-11-28 | 初版：整理现状、阶段 0～6、验收标准 |
| 2026-11-28 | 阶段 0 完成：LED→PC1、SysTick 计数、中断骨架、USBCLK 48 MHz、Hub 复位时序参数化；交叉编译通过，待实板复核 |
| 2026-11-28 | 路线改为 USBFS（PB6/PB7）：更新阶段 0.4 与阶段 1；PA11/PA12 释放，PB6/PB7 不再作 I²C |
| 2026-11-28 | 核实 CH32F203RCT6 无 USBFS；最终选定 CH32F203C8T6（LQFP48），工程切到 D6 / 64K-20K，Hub 复位改 PB1、LED 改 PA0 |
| 2026-11-28 | 换用 CH32F203CBT 新库；RS485 非阻塞发送 + DE 时序、CAN 中断接收/过滤器/错误统计完成，编译通过 |
| 2026-11-28 | 阶段 5：统一帧协议、CRC16、命令分发、USB/RS485/CAN 接入完成，编译通过 |
| 2026-11-28 | **架构变更**：主控固件并入 CH32V307RCT6，与 DAPLink 同芯片同时运行；删除 `Xhub-Core/`。主控 USBFS 改走 PA11/PA12（PB6/PB7 归 DAP 的 USBHS），TinyUSB 独占 USBFS、CherryUSB 独占 USBHS，两栈实测无符号冲突。TIM2 提供 1 ms 时基。交叉编译通过：FLASH 57440 B / 256 KB，RAM 36156 B / 64 KB |
| 2026-11-28 | **工程整理**：原 `XHub-DspLink/` 改名 `Xhub/`，CMake `project(Xhub)`，产物 `build/Xhub.elf`；`Middlewares/` 下四个上游组件移入 `third_party/` 并锁定为未修改快照；双 USB 栈确立为显式架构约定（一栈一控制器，禁止跨栈）。交叉编译通过：FLASH 57404 B / 256 KB，RAM 36156 B / 64 KB |
