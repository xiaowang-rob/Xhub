# X Hub / LCEDA 工作约定

本工作区用嘉立创 EDA 专业版（LCEDA Pro V4.1.105，Linux）设计 X Hub 硬件。
**原理图质量优先于速度**：任何原理图写入都必须可回读、可检查、可复现。

## 已安装的 EDA 自动化工具

| 工具 | 位置 | 用途 |
|---|---|---|
| easyeda CLI + daemon | `.tools/easyeda/bin/easyeda` | **原理图首选**：建库、放件、连线、布局、检查、DRC、回读 |
| easyeda-agent Skill | `.agents/skills/easyeda-agent/` | 工作流与数据契约（Reasonix 自动发现） |
| easyeda-agent MCP | `.tools/easyeda/mcp/` | 12 个 `easyeda_*` 工具，经 daemon 调用 |
| jlcmcp MCP | `jlcmcp/dist/index.js` | PCB 快速操作、BOM/连通性/载流/阻抗计算等 59 个工具 |
| 连接器安装包 | `.tools/easyeda/easyeda-agent-connector.eext` | 一次性导入 EasyEDA |

两者使用**不同的 EDA 扩展**，可共存：

- easyeda-agent → `EDA Agent Connector`，daemon 端口 `60832-60841`；
- jlcmcp → `Run API Gateway` + Bridge Server，端口 `49620-49629`。

一次性设置（在 EasyEDA 内完成）：

1. 高级 → 扩展管理器 → 导入扩展，选择 `.tools/easyeda/easyeda-agent-connector.eext`。
2. 选中 `EDA Agent Connector` → 配置 → 勾选 **允许外部交互**。
3. jlcmcp 另需安装 `Run API Gateway` 扩展并同样允许外部交互。
4. 完全退出并重开 EasyEDA，然后：

```bash
.tools/easyeda/bin/easyeda health
```

`health` 必须显示 daemon、connector、宿主版本、工程与当前文档全部就绪。

若 home 只读导致状态目录不可写，设置：

```bash
export EASYEDA_WORKFLOW_DIR=/home/wxd/github/Xhub/.tools/easyeda/state
```

## 原理图工作流（强制顺序）

1. **读现场**，不猜：
   ```bash
   easyeda health
   easyeda doc ls --project <project> --json
   easyeda sch connectivity --all-pages --project <project> > /tmp/conn.json
   easyeda sch list --project <project> --doc <page-uuid> \
     --include-device-identity --include-pins --include-bbox --include-wires > /tmp/page-before.json
   ```
2. **核对器件身份与数据手册**：用 `easyeda lib by-lcsc --lcsc C…` 或精确 MPN；
   引脚、封装、NC 必须来自真实库记录或 `docs/` 中的官方 PDF，未知不等于悬空。
3. **在源数据里设计**：canonical 连接、核心/外围归属、zone、坐标。
   坐标是原理图 raw 单位（0.01 inch，y 向上），不是 PCB 的 mil。
4. **先 dry-run / 离线校验**：`sch compose`、`sch layout-lint`、`sch check`、
   `sch bridge-check` 尽量先跑；`lib device validate` 用于数据手册建库。
5. **写入**：只用 typed 子命令（`sch apply` / `sch compose` / `sch block-apply` / `lib ...`）。
   禁止用 `debug.exec_js` 或 GUI 点击绕过缺失接口。
6. **回读对账**：身份、逐引脚网络、几何、`saved:true` 必须重新读取确认。
   官方 DRC 与 S5 门禁：
   ```bash
   easyeda sch gate --project <project> --doc <page-uuid>
   ```
   `gate` = layout-lint → check → bridge-check → drc。
7. **显式保存 + 重载 + 再回读**：`saved:false`、缺失或其他类型都视为失败。

## 当前工程状态（2026-12-02）

- 硬件基线见 [Xhub/PROGRESS.md](Xhub/PROGRESS.md)。最近记录来自 2026-11-30 的 EDA 回读，实时工程以重新回读为准。
- 单颗 U6 CH32V307RCT6。RS485 为 USART3 部分重映射，PC10 TX、PC11 RX、PC12 DE。CAN1 为 PB9 TX、PB8 RX。DAP 目标 SWDIO/SWCLK/NRST 为 PA2/PA3/PA1。
- `PCB1` 回读为四层，两个内层名为 `GND` 和 `POW`。投板前需确认厂商叠层、USB 差分规则和官方 DRC。
- 本次 EDA daemon 可运行，尚无窗口接入。固件干净 Release 构建通过，尚待实板验证。

### 固件工程（CMake）

| 工程 | 目标 | 工具链 | 状态 |
|---|---|---|---|
| `Xhub/` | CH32V307RCT6（`D8C`，256K/64K） | MRS `riscv-wch-elf-gcc` | CMSIS-DAP（USBHS）+ 主控功能（USBFS + 统一协议 + RS485 + CAN），交叉编译通过 |

原 `Xhub-Core/`（CH32F203C8T6，ARM Cortex-M3）已整体合并进 `Xhub/`，不再单独存在。
主控业务代码在 `Xhub/User/core/`，USB 在 `Xhub/BSP/usb/core/`。

两路 USB 各用独立控制器 + 独立协议栈，靠不同中断向量的方式共存：

| 角色 | 控制器 | 引脚 | 中断 | 协议栈 | Hub 端口 |
|---|---|---|---|---|---|
| CMSIS-DAP | USBHS | PB6/PB7 | `USBHS_IRQn` (85) | CherryUSB | Port1 |
| 主控 | USBFS | PA11/PA12 | `USBFS_IRQn` (83) | TinyUSB | Port2 |

CherryUSB 与 TinyUSB 都是单实例实现
（CherryUSB `usbd_initialize(void)` 无 bus 参数、全局 `g_usbd_core`；TinyUSB `usbd.c` 里
`static usbd_device_t _usbd_dev`、WCH dcd 直接 `(void)rhport` 并写死寄存器基址），
所以「一个库驱动两路 USB」必须 fork 库本体，本工程不走这条路。约束如下：

- **栈与控制器一一绑定，不得交叉**：CherryUSB 只初始化 USBHS，TinyUSB 只初始化 USBFS。
- **`third_party/` 只放未修改的上游代码**。禁止就地改这三个库的源码；确需适配时在
  `BSP/` 下包一层，或在本文件记录补丁并说明理由。升级方式＝整目录替换 + 重新编译验证。
- **中断入口各归各栈**：`USBHS_IRQHandler` 在 `usb_dc_usbhs.c`，`USBFS_IRQHandler` 在
  `BSP/usb/core/bsp_usb.c`；主控业务中断（USART3/DMA1_CH2/CAN1）统一在 `User/ch32v30x_it.c`。
- 新增 USB 功能先判断它属于 DAP 还是主控，再决定加到哪个栈；不要为了少写代码跨栈调用。

构建：

```bash
cmake -S Xhub -B build-dap -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build-dap --parallel 4
```

- V1.0 当前为 S20-dev1，USB 枚举、RS485 4 Mbps、CAN 对测和硬件周期已有台架证据。DAP SWD 并发另行验证。
- 详细状态见 `Xhub/PROGRESS.md`。
- 仓库总览见根目录 `README.md`。

## 质量红线

- 不凭截图或外观判断连接；以逐引脚网表和官方 API 回读为准。
- 引脚与 flag 重叠不算连接：必须 `pin → 非零导线 → flag/port`。
- 同模块外围优先真实正交导线，不把相邻外围拆成整页同名标签。
- 改源数据后重新生成计划；不手改 SVG、队列坐标或回读结果来“对齐”目标。
- 部分成功、超时、stale ID：先回读再修，不盲目重试。
- 提交前原理图必须有：连接性检查、layout-lint、bridge-check、官方 DRC、保存证据。
- 器件替换保留位号、位置、uniqueId；pinDiff 非空必须修线并复检。

## jlcmcp 的定位

jlcmcp 的原理图能力只有 `sch_get_state` / `sch_get_netlist` / `sch_run_drc` /
`sch_generate_from_netlist`，不足以做高质量原理图设计。它用于：

- PCB 侧批量操作（移动、布线、铺铜、丝印、DRC、BOM、连通性、载流）；
- 阻抗/线宽计算；
- 与 easyeda-agent 交叉验证同一工程的结果。

**原理图设计、布局、检查和修复默认用 easyeda-agent**，jlcmcp 仅作 PCB 与计算补充。

## 项目资料

- `docs/X_Hub_CH32F203RCT6_Hardware_Design_Guide_V1.0.md`：双 MCU 阶段的历史资料。当前单 MCU 配置见 `Xhub/PROGRESS.md`。
- `docs/X_Hub_Firmware_Implementation_Plan_V1.0.md`：固件实现计划与阶段状态。
- 数据手册/参考手册：
  - `docs/C5341183_单片机(MCU-MPU-SOC)_CH32F203C8T6_规格书_WJ1212168.PDF`
  - `docs/CH32V307DS0.PDF`
  - `docs/CH32FV2x_V3xRM.PDF`
  - `docs/C16251_USB集线器_USB2514B-AEZC-TR_规格书_WJ205688.PDF`
  - `docs/C2846043_USB转换芯片_CH343P_规格书_WJ1666615.PDF`
- 建库与外围参数必须引用上述手册的页码/表格；原理图状态以 EasyEDA 实时回读为准。
