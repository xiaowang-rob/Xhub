# X Hub

USB 2.0 四口 Hub 硬件与固件工程：CH32F203C8T6 主控 + CH32V307RCT6 DAPLink + CH343P USB 串口 + USB2514B Hub。

## 目录

| 目录 | 内容 |
|---|---|
| `Xhub-Core/` | 主控固件（C8T6，TinyUSB + 统一协议 + RS485 + CAN） |
| `XHub-DspLink/` | DAPLink 固件（CH32V307RCT6，CMSIS-DAP，USBHS） |
| `docs/` | 硬件设计基线、数据手册、固件实现计划 |
| `design/` | EDA 原理图数据、回读证据、检查报告 |
| `jlcmcp/` | 嘉立创 EDA MCP 工具（PCB / 计算） |
| `.tools/easyeda/` | easyeda CLI、daemon 与连接器 |

## 构建

### 主控固件（ARM）

```bash
cmake -S Xhub-Core -B build-core -G Ninja \
      -DCMAKE_TOOLCHAIN_FILE="$PWD/Xhub-Core/arm-gcc.cmake" \
      -DCMAKE_BUILD_TYPE=Debug
cmake --build build-core --parallel 4
```

工具链：MRS `arm-none-eabi-gcc` 9.3.1；目标 `CH32F203C8T6`（64K Flash / 20K RAM）。

### DAPLink 固件（RISC-V）

```bash
cmake -S XHub-DspLink -B build-dap -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build-dap --parallel 4
```

工具链：MRS `riscv-wch-elf-gcc` 12.2.0；目标 `CH32V307RCT6`（256K Flash / 64K RAM）。

## 文档

- 硬件设计基线：`docs/X_Hub_CH32F203RCT6_Hardware_Design_Guide_V1.0.md`
  （文件名沿用旧型号，正文已按 CH32F203C8T6 更新）
- 固件实现计划：`docs/X_Hub_Firmware_Implementation_Plan_V1.0.md`
- 主控进度：`Xhub-Core/PROGRESS.md`
- DAPLink 进度：`XHub-DspLink/PROGRESS.md`

## 当前状态

- 两套固件均可交叉编译；**尚未实板验证**。
- 主控：USBFS + TinyUSB Vendor、统一帧协议、RS485 非阻塞发送、CAN 中断接收。
- DAPLink：USBHS CMSIS-DAP，SWD 引脚 PB0/PB1/PA15，PA0/PA1 状态 LED。
