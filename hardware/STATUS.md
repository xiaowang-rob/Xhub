# XHub 原理图实施状态（2026-11-27）

依据 `docs/X_Hub_CH32F203RCT6_Hardware_Design_Guide_V1.0.md` 与 CH32F203DS0 V2.5 手册实施。

> 本文保存 2026-11-27 的原理图实施和验收记录。当前单 MCU 设计状态及待验证项见 [Xhub/PROGRESS.md](../Xhub/PROGRESS.md)。

## 已完成并验收

### MCU 页（新建，A4，UUID `de1a137695d30ba6`）

- 器件 16 个：U7 CH32F203RCT6(C5137038)、C1–C7 去耦/储能、C8 NRST、C9/C10 HSE 负载、
  X1 8 MHz（CL=20 pF，两侧 30 pF 按 5 pF 寄生估算）、R1 VDDA 10 Ω、R2/R3 BOOT 下拉、
  J1 标准 10-pin 1.27 mm SWD。
- 连接方式：电源/地使用 `3V3`、`3V3_A`、`GND` 符号；页内信号使用网络标签；
  MCU 关键网络逐脚回读正确（3V3/3V3_A/GND、HSE_IN/OUT、NRST、BOOT0/1、SWDIO/SWCLK、
  USB_DM/DP、CAN_RX/TX、RS485_TX/RX/DE、HUB_SCL/SDA/RESET_N、LED_STATUS）。
- PC14/PC15（不装 32.768 kHz）明确 NC；J1 的 SWO/KEY/NC 脚明确 NC。
- 33 个未使用 GPIO 保留悬空（文档 4.3 备用引脚），未批量打 NC。
- `sch gate`：verdict pass、0 blockers（layout-lint/clusters/bridge-check/DRC）。
- `sch save` 返回 `saved:true`，`doc reload` 后全新回读对账通过。

### CAN/485 页（UUID `a8c594c1de3acf6e`）

- 器件 12 个：U2 TCAN1042VDRQ1、U4 THVD1450DGKR、C11–C13 去耦、R4/R5 120 Ω 终端、
  R6 10 kΩ DE 下拉、D1 PESD1CAN、D2 CDSOT23-SM712、J2/J3 KF128-5.08-3P。
- U2：VCC=USB_UP_VBUS_5V、VIO=3V3、STB 接 GND（正常模式）、TXD/RXD 接 MCU_CAN_TX/RX。
- U4：VCC=3V3、DI/RO 接 MCU_RS485_TX/RX、DE 与 /RE 同接 MCU_RS485_DE、R6 保证复位接收态。
- CANH/CANL 与 A/B 各带 120 Ω 终端、TVS 与 3-pin 端子。
- `sch gate`：verdict pass、0 blockers；`saved:true`；`doc reload` 后逐脚回读一致。

### HUB 页（UUID `4c39f5bae4cd6bcc`）

- 器件 19 个：U3 USB2514B、U1 CH343P、X2 24 MHz、C14–C21、R7–R10，以及 Port4 的
  J5 USB-C 母座、R20/R21 56 kΩ CC 上拉、D4 USBLC6-2SC6。
- USB2514B：CFG_SEL0/1 接地（内部默认 + strap）、TEST 接地、VBUS_DET 两个 100 kΩ 分压、
  RBIAS 12 kΩ、CRFILT/PLLFILT 0.1 µF、24 MHz 晶振 + 15 pF 负载、RESET_N 10 kΩ 上拉并接
  MCU_HUB_RESET_N、LOCAL_PWR/NON_REM 设 self-powered。
- CH343P：VDD5=USB_UP_VBUS_5V、VIO=3V3、V3 外接 0.1 µF、UD± 直连 USB_DN3_DP/DM、
  VBUS 接 5V、串口与 MODEM 信号引出为 UART_* 网络。
- `sch gate`：verdict pass、0 blockers；`saved:true`；`doc reload` 后逐脚回读一致。

### POWER 页（新建，A4，UUID `10bcf2e121e77fc6`）

- 器件 20 个：J4 USB-C 16P、R11/R12 5.1 kΩ CC 下拉、D3 USBLC6-2SC6、U5 AMS1117-3.3、
  C22/C23 10 µF、C24 100 nF、U8–U11 TPS2553、R13–R16 49.9 kΩ（约 500 mA 限流）、C25–C28。
- 5V 输入来自 USB-C VBUS（USB_UP_VBUS_5V），AMS1117 产生 3V3；4 路 TPS2553 的 EN 接
  HUB_PRTPWR1..4、FAULT# 接 HUB_OCS_N1..4、OUT 引出 USB_PORT1..4_5V。
- `sch gate`：verdict pass、0 blockers；`saved:true`；`doc reload` 后逐脚回读一致。

### DAP 页（UUID `f10ea17a0692d8f0`）

- 器件 14 个：U6 CH32V307RCT6、X3 8 MHz、C29–C34 去耦、C35/C36 负载、C37、R17–R19。
- 3.3V 去耦、8 MHz HSE、NRST 上拉+电容、BOOT0/BOOT1 下拉、USB HS（PB6/PB7）接
  USB_DN1_DM/DP、SWD 烧录引脚引为 DAP_SWDIO/DAP_SWCLK。
- SWD 输出：PB0（pin26）→ `TARGET_SWDIO`、PB1（pin27）→ `TARGET_SWCLK`，与 Port4 的
  SBU1/SBU2 同网，作为 DAPLink 的目标 SWD 输出。
- `sch gate`：verdict pass、0 blockers；`saved:true`；`doc reload` 后逐脚回读一致。

## 已完成补充

- 五页均已用显式功能框（`sch frame apply`）标注：MCU、CAN/485、HUB、POWER、DAP；
  框按器件 + 位号并集生成，不压图签；保存重载后五页门禁仍为 pass。

## 端口符号统一（2026-11-27 晚，五页）

按"所有信号线用端口符号、电平用电平符号"重做五页标志体系：

- **信号网络标签全部替换为端口**：`net_label` → `net_port_in` / `net_port_out` / `net_port_bi`，
  逐处 `sch disconnect` → `sch connect` 重建 stub，方向沿用原引出方向、offset 沿用原 stub 长度。
- **电平保持电源/地符号**：37/17/46/43/29 个 power/ground `netflag` 未动。
- 数量：MCU 28、CAN/485 23、HUB 62、POWER 34、DAP 19，**合计 166 处**，0 失败。
  可复现清单：`design/netport-plan.json`。
- 端口类型按信号流向分配：`TX/OUT/SCL/DE → OUT`；`RX/IN/DET/NRST/BOOT/CS/SWCLK → IN`；
  `SDA/USB_D±/CAN_H·L/RS485_A·B/CC/晶振/滤波/偏置 → BI`。
- 每页均 `saved:true`、`doc reload` 成功、**重载后逐引脚网络零变化、0 残留网络标签**。
- 遗留：HUB `USB_P4_CC2` 标签所在竖直导线两端均无引脚（孤线），保留未换端口。

### 实测技术约束（决定了能做到什么）

- 官方 `eda.sch_PrimitiveAttribute.createNetLabel(x, y, net)` **没有 rotation 参数**，
  `sch connect/netflag --rotation` 对 `net_label` 被忽略（SVG 仍 `rotate(0)`）——
  **纯网络标签文字在当前工具链下无法旋转**。
- `net_port_*` 可旋转（SVG 实测 `rotate(-90)`），但文字沿端口方向排布、长约 9.2~10.5 单位/字符；
  `rotation 90`（向下引出）时文字朝器件，`270/0/180` 时朝外。
- 因此端口化后符号占位远大于原标签：clusters 报组间重叠与部分组出图纸；引脚外向约束
  （几何守卫要求首段导线沿引脚外向）使器件上沿引脚无法改为水平引出。
- MCU 的 `MCU_BOOT0/MCU_SWCLK/MCU_CAN_RX` 已把 stub 收紧到 20，把图纸越界从 3 个 ERROR 降为 0 ERROR（仅剩属性超界 WARN）。

## 未决事项（按优先级）

1. **DAP SWD 输出脚待固件确认**：已按推荐使用 PB0→TARGET_SWDIO、PB1→TARGET_SWCLK，
   与 Port4 的 SBU1/SBU2 同网；若固件改用其他 GPIO，只需改这两个网络标签。
2. **Port1–3 未画外部连接器**：它们是板内固定设备（DAP/MCU/CH343P），目前由 USB_DN1..3
   网络标签连接；Port4 的 USB-C 母座与 ESD 已完成。
3. **TVS 引脚方向**：D1 PESD1CAN、D2 SM712 的引脚归属须对照原厂手册复核。
4. **终端电阻可配置**：当前直接装 120 Ω；如需跳帽/焊盘可选，应改为可拆结构。
5. **备用 GPIO 注释**：未加"默认状态见固件"的文字说明。
6. **落点带痕 WARN**：U7:48、C2、J1 等附近仍有标签轻微重叠。
7. **端口化后的版面失败项**（2026-11-27 晚）：端口符号文字占位远大于原网络标签，
   导致 clusters 组间重叠、POWER/DAP 各有 3 个组与属性超出图纸可用区；
   要恢复 `sch gate` 全 PASS，需按端口实际占位重排五页布局（断线重连），
   或改用更短网络名 / 增大图幅。
8. **HUB 页 2 个 orphan-tree**：bridge-check 仍判 PASS，但存在两棵未挂器件的线树，宜清理。
9. **HUB `USB_P4_CC2` 孤线标签**：所在竖直导线两端无引脚，未换成端口，建议删除或补连接。


## 最终门禁摘要（竣工核对）

| 页面 | clusters | check | 其他阶段 | 端口数 |
|---|---|---|---|---|
| MCU `de1a137695d30ba6` | FAIL 6 重叠 / 1 出图纸 | PASS 0 error | layout-lint/bridge-check/drc PASS | 28 |
| CAN/485 `a8c594c1de3acf6e` | FAIL 5 重叠 | PASS 0 error | layout-lint(1 tight)/bridge-check/drc PASS | 23 |
| HUB `4c39f5bae4cd6bcc` | FAIL 8 重叠 / 1 出图纸 | PASS 0 error | layout-lint/drc PASS；bridge-check 2 orphan-tree | 62 |
| POWER `10bcf2e121e77fc6` | FAIL 12 重叠 / 3 出图纸 | FAIL 3 out-of-sheet | layout-lint/bridge-check/drc PASS | 34 |
| DAP `f10ea17a0692d8f0` | FAIL 6 出图纸 | FAIL 3 out-of-sheet | layout-lint/bridge-check/drc PASS | 19 |

端口化（2026-11-27 晚）后五页 `sch gate` 均为 FAIL，失败项全部来自**端口符号的文字占位**
（clusters 组间重叠、部分组与属性超出图纸可用区），是本次"信号标签全换端口"的已知代价，
用户已明确接受；`layout-lint`、`bridge-check`、官方 `drc` 仍全部 PASS，电气连接与引脚网表
经 `doc reload` 后逐脚回读零变化。
原始门禁报告：`design/evidence/portify-gate-*.txt`。

DRC 告警为工程级非阻塞项（含未用 GPIO 浮空等），不等于投板验收通过。


## 证据与可复现文件

- `design/evidence/`：原始快照、放件/布线队列、门禁报告、图签属性。
- `design/checkpoints/`：每次写入前的页面检查点（可 `sch checkpoint restore`）。
- `design/*.json`：放件、连接、走线队列。
- 状态目录显式使用 `EASYEDA_CHECKPOINT_DIR` / `EASYEDA_WORKFLOW_DIR`（home 只读）。
