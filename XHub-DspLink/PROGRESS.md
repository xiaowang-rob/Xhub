# X Hub DAPLink 固件进度

- 目标 MCU：CH32V307RCT6（LQFP64，256 KB Flash / 64 KB RAM）
- 固件来源：`prosper00/CH32V305-DAPLink-HS`（WCH-LinkE 替代固件，USB HS）
- 本地源仓库：`/home/wxd/github/CH32V305-DAPLink-HS`
- 本工程：`XHub-DspLink`（根目录即 CMake 工程），CLion CMake

## 硬件对应

| 信号 | 引脚 | 说明 |
|---|---|---|
| 目标 SWCLK | PB1 (27) | `TARGET_SWCLK` |
| 目标 SWDIO | PB0 (26) | `TARGET_SWDIO` |
| 目标 NRST | PA15 (50) | `TARGET_NRST`，开漏 |
| USBHS DM/DP | PB6/PB7 (58/59) | 接 Hub Port1 |
| 自身 SWD | PA13/PA14 (46/49) | 1×4 烧录排针 U12 |
| HSE | OSC_IN/OUT (5/6) | 8 MHz 石英晶体 |
| 目标电平 | — | 固定 3.3 V，不引出 VTref |

## 工程结构（与 Xhub-Core 对齐）

```
XHub-DspLink/
├── BSP/swd/DAPHost/        SWD bit-bang 主机实现
├── Middlewares/
│   ├── CherryUSB/          USB 设备栈（usb_dc_usbhs.c）
│   ├── CherryDAP/          CMSIS-DAP 命令与描述符
│   └── CherryRB/           环形缓冲
├── Core/                   RISC-V 内核启动代码
├── Debug/                  延时与 printf
├── LD/Link.ld              256K Flash / 64K RAM
├── Peripheral/             CH32V30x 标准外设库
├── Startup/                startup_ch32v30x_D8C.S
├── User/                   main / DAP_config / usb_config / usb2uart
├── CMakeLists.txt
└── PROGRESS.md
```

## 构建

工具链：MRS 自带 `riscv-wch-elf-gcc` 12.2.0

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 4
```

产物：`build/XHub-DAP.elf`、`.hex`、`.bin`。

最近一次结果：

```
FLASH 42508 B / 256 KB (16.22%)
RAM   29512 B / 64 KB  (45.03%)
```

## 已做的移植

| 文件 | 修改 |
|---|---|
| `User/DAP_config.h` | `PIN_CLK=PB1`、`PIN_DIO=PB0`、`PIN_nRESET=PA15`；`DAP_JTAG=0`；`CPU_CLOCK=96 MHz`；无状态 LED |
| `Ld/Link.ld` | CH32V307 的 256 KB Flash / 64 KB RAM |
| `User/main.c` | 保留 SWD（`AFIO->PCFR1` SWJ_CFG=010），释放 PA15；移除原板的电源使能/IAP 检测 |
| `CMakeLists.txt` | RISC-V GCC 12.2.0、D8C 启动；WCH-LinkE 替代固件（USB HS）
| 目录 | CherryUSB/CherryDAP/CherryRB 移到 `Middlewares/`，DAPHost 移到 `BSP/swd/`，`Ld` 改为 `LD` |

## 未验证

- CMSIS-DAP 在电脑上的枚举；
- 读目标 IDCODE、SWD 速率；
- 通过 Port4 的 SBU1/SBU2 + NRST 烧录目标板；
- 目标板 3.3 V 电平匹配（VTref 未引出）。

## 注意

- 固件默认 VID/PID 为 CMSIS-DAP 标准 `0x0D28/0x0204`。
- `uartx_preinit()` 仍初始化 USART3（PB10/PB11），本板未引出，不影响功能。
- 修改 `DAP_config.h` 的引脚后，必须同步检查 `PORT_*`、`PIN_*` 里的 GPIO 端口与 CFGLR/CFGHR 位移。
