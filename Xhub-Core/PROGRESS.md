# X Hub 固件进度

- 更新日期：2026-11-28
- 硬件基线：`docs/X_Hub_CH32F203RCT6_Hardware_Design_Guide_V1.0.md`
- 实现计划：`docs/X_Hub_Firmware_Implementation_Plan_V1.0.md`

## 目标平台

| 项目 | 值 |
|---|---|
| MCU | CH32F203C8T6（LQFP48，64 KB Flash / 20 KB SRAM） |
| 外设库 | `ch32` 仓库生成的 `CH32F203CBT` 基本库（已复制进 `Peripheral/`、`Core/`、`Startup/`、`Debug/`） |
| 编译宏 | `CH32F20x_D6` |
| 启动文件 | `Startup/startup_ch32f20x_D6.S` |
| 链接脚本 | `LD/CH32F203CBT6.ld`（64K / 20K） |
| USB 栈 | TinyUSB 0.21.0，`Middlewares/tinyusb/` |
| USB 控制器 | USBFS（PB6/PB7），`USBFS_IRQn = 43` |

## 已完成

### 平台与构建

- 用 `CH32F203CBT` 新库整体替换旧库，保留 `User/` 业务代码。
- 修复新库 `Peripheral/inc/ch32f20x_opa.h` 的 `#include "ch32F20x.h"` 大小写问题（Linux 下大小写敏感）。
- 时钟：HSE 8 MHz ×18 = 144 MHz；`RCC_USBCLKConfig(PLLCLK_Div3)` → USB 48 MHz。
- 延时：`Delay_Us/Ms` 改用 DWT 周期计数；SysTick 配置为 1 ms 时基，供 TinyUSB `tusb_time_millis_api`。
- CMake：`User/*.c` + `BSP/usb/*.c` + 指定的 TinyUSB 源文件；链接脚本指向 `CH32F203CBT6.ld`。

### 板级

| 功能 | 引脚 |
|---|---|
| Hub `RESET_N` | PB1 (pin 19)，R8 10k 上拉 |
| 状态 LED | PA0 (pin 10)，**低电平点亮**，R14 1k |
| RS485 TX/RX | PA2 / PA3 (pin 12 / 13) |
| RS485 DE | PB0 (pin 18) |
| CAN1 RX/TX | PB8 / PB9 (pin 45 / 46)，CAN1 重映射 |
| USBFS DM/DP | PB6 / PB7 (pin 42 / 43) |
| SWD | PA13 / PA14 (pin 34 / 37) |

### USB Device

- TinyUSB Vendor 类，USBFS 全速设备。
- `USBFS_IRQHandler` → `tusb_int_handler(0, true)`。
- 描述符与字符串已实现；VID/PID 暂用 `0x1209/0x0001` 占位。
- `bsp_usb_vendor_send()` 非阻塞发送；接收字节直接喂给协议层。

### RS485

- 发送：1 KB 环形队列 → DMA1_CH7 → DMA TC 中断 → 等 USART TC → 释放 DE → 自动续发。
- 接收：DMA1_CH6 循环 512 B。
- 统计：`rx_bytes`、`rx_overflows`、`tx_bytes`、`tx_dropped`、`tx_errors`。

### CAN

- RX0 中断接收，32 帧环形队列；队列满计 `rx_dropped`。
- `CAN1_SetFilter(id, mask)` 标准帧过滤器。
- SCE 中断读取 `CAN1->ERRSR`（TEC[23:16]、REC[31:24]）更新统计；`ABOM` 自动 Bus-Off 恢复并计数。

### 协议层

- USB/RS485 帧：`A5 5A cmd len_lo len_hi payload crc16`，CRC16-CCITT（0x1021，初值 0xFFFF）。
- CAN 短帧：`data[0]=cmd`，`data[1..6]` 为 payload，无软件 CRC。
- 命令：`PING`、`GET_STATUS`、`SET_LED`、`HUB_RESET`、`RS485_TX`、`CAN_TX`、`GET_STATS`。
- 三个通道均可收发；CAN 回复与请求同 ID。

## 构建验证

```bash
cmake -S . -B <build-dir> -G Ninja \
      -DCMAKE_TOOLCHAIN_FILE=<repo>/Xhub-Core/arm-gcc.cmake \
      -DCMAKE_BUILD_TYPE=Debug
cmake --build <build-dir> --parallel 4
```

最近一次结果：

```
text 13288  data 64  bss 8156  → 21.5 KB
```

64 KB Flash 余量约 50.7 KB，20 KB SRAM 余量约 11.9 KB。

**这是交叉编译验证，不是实板验证。**

## 已知限制

- 未实板验证：USB 枚举、Bulk/协议收发、RS485 4 Mbps、CAN 总线对测都还没有上板证据。
- RS485 RX 溢出计数只有字段，精确检测需要 DMA HT/TC 中断配合；IDLE 帧边界未做。
- CAN 发送完成中断（`CAN_IT_TME`）未使能，`CAN1_TxIrqHandler` 目前不会触发。
- DAP（Port1）与 CH343P（Port3）都是 Hub 下游 USB 设备，主控作为 USB Device 无法主动通信；协作只能由主机侧软件完成，固件不参与。
- 未枚举阶段 100 mA 控制、IWDG、分级日志尚未实现。
- VID/PID 仍是占位值，量产前必须替换。

## 主要代码位置

| 文件 | 内容 |
|---|---|
| `User/Main.c` | 入口，只调用 `Board/App` |
| `User/app.c/.h` | 初始化顺序、主循环、通道接入协议 |
| `User/protocol.c/.h` | 帧编解码、CRC16、命令分发 |
| `User/board.c/.h` | 引脚映射、LED、Hub 复位 |
| `User/rs485.c/.h` | RS485 非阻塞发送与接收 |
| `User/can_bus.c/.h` | CAN 中断接收、过滤器、错误统计 |
| `User/ch32f20x_it.c/.h` | 中断向量转接、SysTick 计数 |
| `BSP/usb/bsp_usb.c/.h` | TinyUSB 初始化、描述符、IRQ |
| `BSP/usb/bsp_usb_vendor.c/.h` | Vendor 收发、协议接入 |
| `BSP/usb/tusb_config.h` | TinyUSB 配置 |
| `LD/CH32F203CBT6.ld` | 64K Flash / 20K SRAM |

## 下一步

1. 实板验证：USB 枚举 → `PING` / `GET_STATUS` → Bulk 数据；再测 RS485 4 Mbps 与 CAN 对测。
2. 补 RS485 RX 溢出计数与 IDLE 帧边界。
3. 阶段 6：IWDG、启动自检、未枚举 100 mA 配合、日志。
