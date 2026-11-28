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

## 当前工程状态（2026-11-28）

### 原理图（EasyEDA 工程 `XHub`）

- 页面：`MCU`、`HUB`、`CAN/485`、`DAP`、`POWER`、`接口`、`PCB1`。
- 主控 U10 = **CH32F203C8T6**（LQFP48，64K Flash / 20K SRAM）；DAP U6 = CH32V307RCT6；Hub U3 = USB2514B；USB-UART U1 = CH343P。
- 主控 USB 使用 **USBFS（PB6/PB7）→ Hub Port2**；PA11/PA12 悬空。
- DAP USB 使用 **USBHS（PB6/PB7）→ Hub Port1**；目标 SWD = PB0/PB1，NRST = PA15；状态 LED = PA0/PA1。
- 主控状态 LED = PA0（低电平点亮）；Hub `RESET_N` = PB1。
- Port4 由 U11 TPS2553 单独供电；3.3 V 由 U5 AMS1117 产生。
- **最近一次完整 `sch gate` 发生在端口化改造之后：clusters / out-of-sheet 为 FAIL，电气 layout-lint / bridge-check / DRC 为 PASS。**
  此后又改了 C8T6 主控、DAP 晶振与 LED，**尚未重新跑 gate**；投板前必须对全部页面重跑并回读。

### 固件工程（CMake）

| 工程 | 目标 | 工具链 | 状态 |
|---|---|---|---|
| `Xhub-Core/` | CH32F203C8T6（`CH32F20x_D6`，64K/20K） | MRS `arm-none-eabi-gcc` | TinyUSB Vendor + 统一协议 + RS485 + CAN，交叉编译通过 |
| `XHub-DspLink/` | CH32V307RCT6（`D8C`，256K/64K） | MRS `riscv-wch-elf-gcc` | CMSIS-DAP，USBHS，交叉编译通过 |

构建：

```bash
cmake -S Xhub-Core -B build-core -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE="$PWD/Xhub-Core/arm-gcc.cmake" -DCMAKE_BUILD_TYPE=Debug
cmake --build build-core --parallel 4

cmake -S XHub-DspLink -B build-dap -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build-dap --parallel 4
```

- 两套固件均**未实板验证**：USB 枚举、RS485 4 Mbps、CAN 对测、DAP SWD 都还没有上板证据。
- 详细状态见 `Xhub-Core/PROGRESS.md`、`XHub-DspLink/PROGRESS.md`。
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

- `docs/X_Hub_CH32F203RCT6_Hardware_Design_Guide_V1.0.md`：硬件设计基线；正文已按 CH32F203C8T6 更新，文件名沿用旧型号。
- `docs/X_Hub_Firmware_Implementation_Plan_V1.0.md`：固件实现计划与阶段状态。
- 数据手册/参考手册：
  - `docs/C5341183_单片机(MCU-MPU-SOC)_CH32F203C8T6_规格书_WJ1212168.PDF`
  - `docs/CH32V307DS0.PDF`
  - `docs/CH32FV2x_V3xRM.PDF`
  - `docs/C16251_USB集线器_USB2514B-AEZC-TR_规格书_WJ205688.PDF`
  - `docs/C2846043_USB转换芯片_CH343P_规格书_WJ1666615.PDF`
- 建库与外围参数必须引用上述手册的页码/表格；原理图状态以 EasyEDA 实时回读为准。
