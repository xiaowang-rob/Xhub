# XHub · Xshared（X分享站）开源硬件与通信工具

USB 2.0 四口 Hub + CMSIS-DAP 调试器 + CAN / RS485 通信主控一体板：单颗 `CH32V307RCT6`（DAPLink + 主控双角色）+ `CH343P` USB 串口 + `USB2514B` Hub。

> 遵循 **Xshared（X分享站）** 多领域开源工程规范（`hardware/` + `firmware/` + `software/`）。

**[下载 Windows 64 位免安装包](https://github.com/xiaowang-rob/Xhub/releases/download/v1.2.3/Xhub-v1.2.3-win64.zip)** · [Ubuntu / Linux](software/linux.md) · [第一次收发](software/使用说明.md) · [Python SDK](software/README.md) · [问题反馈](https://github.com/xiaowang-rob/Xhub/issues)

**Windows** 用户请完整解压上方免安装包。**Ubuntu** 用户请先按 [Linux 指南](software/linux.md) 安装 USB 权限规则并验证读写权限。若看到 `no langid` 或 `Access denied`，请先检查这一步。

收到预烧录的板子，保持外供口空载，用 USB 数据线接电脑。打开 Xhub-tool，点「连接设备」。能看见固件版本、CAN 和 RS485 当前速率就说明主控连接成功。暂时没有对端时，报文表为空是正常的。

![Xhub-tool 只读监测示例](media/monitor.png)

*示例使用模拟数据。SDK 控制时，四个标准 ID 分别以 5、10、20、50 Hz 入队。独立调试时发送和配置按钮可用。*

---

## 一、拿到板子怎么用（Windows 3 分钟上手）

### 1. 下载免安装包（无需安装 Python）
前往本仓库 [**Releases 页面**](https://github.com/xiaowang-rob/Xhub/releases/latest) 下载最新 Windows 免安装压缩包 **`Xhub-v1.2.3-win64.zip`**，解压到任意英文/中文路径即可使用（**请保持解压目录完整，不要单独把 `.exe` 移走，烧录需同目录的 `wchisp.exe`**）。

压缩包内含：
- `Xhub-tool-v1.2.3.exe`：上位机工具（同时支持 v1.2 与 v1.0 硬件）
- `wchisp.exe`：[ch32-rs 的 USB ISP 工具](https://github.com/ch32-rs/wchisp)
- `firmware/Xhub-Firmware-v1.0.1.bin`（**仅限 v1.0 硬件**）
- `firmware/Xhub-Firmware-v1.2.2.bin`（**仅限 v1.2 硬件**）
- `快速上手.txt`、`versions.json` 与 `SHA256.txt` 校验清单

### 2. 插线与驱动（Windows 10 / 11）
用 Type-C 数据线将 XHub 接入电脑，在设备管理器中分别检查以下接口：
- **XHub-Core**（WinUSB，供 `Xhub-tool` 和 Python SDK 使用，负责 CAN / RS485）
- **XHub CMSIS-DAP**（直接供 Keil / OpenOCD / pyOCD / Probe-RS 进行目标板 SWD 调试与烧录）
- **CH343 USB 串口**（标准 COM 口，供第三方串口助手使用）

> [!WARNING]
> **上电安全提示**：当板载外供保护未触发故障时，固件默认会开启对外供电（5 V / 3.3 V）。**接入外部负载或目标板前，请先核实目标板供电与共地，避免短路或倒灌。**

### 3. 打开上位机开始通信
1. 双击运行 **`Xhub-tool-v1.2.3.exe`**，点击右上角 **「连接设备」**；
2. 连接成功后顶部会显示固件声明的目标板号和固件版本，实际板号以 PCB 丝印为准（如 `目标硬件 v1.2 · 固件 v1.2.2 · 版本匹配`）；
3. 左侧导航栏切换功能：
   - **CAN 页**：默认 `500 kbit/s`（可在线切换 `125k / 250k / 500k / 1000k`，点击「应用配置」生效；断电后恢复默认）。支持单帧发送、多 ID 软件周期、**单标准 ID 硬件周期（200～60000 µs）**、实时速率曲线、按 ID 汇总/逐帧记录、CSV 导出与持续落盘。
   - **RS485 页**：默认 `115200 8N1`（可选至 4.5 Mbps，实际需对端和线路支持）。支持 `HEX`、`UTF-8`、`Modbus RTU` / `Modbus ASCII` 自动校验与快捷读寄存器。
   - **只读监测（v1.2.2 / v1.0.1 新增）**：当你的 Python SDK / ROS 2 脚本正在控制板子时，仍可同时打开 `Xhub-tool` 进行只读监测（无需断开脚本）。

### 4. 如何升级固件（非必需，出厂已刷好）
> [!CAUTION]
> **v1.0 与 v1.2 严禁混刷！** 两版板子使用同一颗 `CH32V307RCT6`，BOOT 模式无法自动识别板号。将 v1.0 固件刷入 v1.2 会驱动新板电流检测线。烧录前务必核对 PCB 丝印版本号！

1. 在上位机先点 **「断开连接」**，仅接入当前要升级的一块 XHub；
2. **按住板载 BOOT 键不松** → 重新插上 USB 上电 → 松开 BOOT 键；
3. 切换到左侧 **「固件」** 页 → 点 **「刷新设备」** 并选中列出的 `CH32V307RCT6` BOOT 设备；
4. 点击 **「浏览…」** 选择与实板丝印一致的 `.bin` 文件（v1.0 选 `Xhub-Firmware-v1.0.1.bin`，v1.2 选 `Xhub-Firmware-v1.2.2.bin`），核对 SHA-256 后点击 **「烧录并复位」**，等待自动校验完成即可。

### 5. 常见问题速查
- **点「连接设备」提示找不到设备**：检查 Type-C 线是否为纯充电线（需数据线）；确认没有其他 `Xhub-tool` 或 Python 脚本独占控制口；若设备管理器中 `XHub-Core` 带黄色感叹号，请确认系统为 Win10/11 且未被旧驱动覆盖（**不要修改 CMSIS-DAP 的驱动**）。
- **串口（CH343）不出现 COM 口**：部分精简版 Windows 需安装 WCH 官方 CH343SER 驱动。
- **Linux 用户**：按 [Linux 快速开始](software/linux.md) 设置主控 USB 权限，再从桌面终端启动。

---

## 二、版本矩阵与硬件说明

硬件采用 `v主版本.次版本`。固件和上位机各自使用 `v主版本.次版本.迭代号`，前两位标识适配系列，第三位独立递增。S20 等编号仅用于研发记录。

| 硬件 | 固件 | USB `bcdDevice` | 对应上位机 |
|---|---|---|---|
| v1.0（维护版） | `Xhub-Firmware-v1.0.1.bin` | `010e`（旧 `v1.0.0` 为 `010d`） | `Xhub-tool-v1.2.3.exe` |
| v1.2（现行版） | `Xhub-Firmware-v1.2.2.bin` | `0122`（旧 `0120` / `0121`） | `Xhub-tool-v1.2.3.exe` |

上位机 `v1.2.3` 向下兼容 `v1.0.x`。v1.1 跳过。v1.2 硬件引脚差异与实测记录详见 [docs/hw-v1.2.md](docs/hw-v1.2.md)。

| 入口 | 用途 |
|---|---|
| [versions.json](versions.json) | 当前固件/工具版本与 SHA-256 基线 |
| [software/README.md](software/README.md) | PySide6 上位机、Python SDK（含 ROS 2 / vcan）与接口文档 |
| [hardware/datasheets.md](hardware/datasheets.md) | 核心芯片与立创器件索引 |
| [scripts/stages/s20/README.md](scripts/stages/s20/README.md) | 100 Hz～5 kHz 硬件周期与台架数据 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 阶段进度与待验证项 |
| [CHANGELOG.md](CHANGELOG.md) | 版本演进记录 |

---

## 三、目录结构

| 目录 | 内容 |
|---|---|
| `firmware/` | 单芯片固件：CMSIS-DAP（USBHS + CherryUSB）+ 主控功能（USBFS + TinyUSB + RS485 + CAN），`third_party/` 锁定上游 |
| `software/` | PySide6 + Fluent-Widgets + pyqtgraph 分层上位机（`gui/`）、Python SDK（`sdk/`）与 ROS 2 / vcan 桥接（`ros2/`） |
| `tests/` | 顶层离线回归测试入口（SDK、ISP 守卫、GUI 分层） |
| `hardware/` | 开源硬件资料索引（`datasheets.md`；发布时按需放入 `lceda/`、`schematic/`、`pcb/`、`bom/`） |
| `docs/` | 研发路线、固件计划、引脚与 PCB 笔记、手册索引（大体积 PDF 放 `.local/`） |
| `scripts/` | 离线可复现构建（`baseline.py`）、ISP 预检（`isp.py`）与阶段台架脚本（`stages/`） |
| `media/` | Xshared 展示图、架构图与演示素材 |

---

## 四、开发者构建与测试（离线）

构建环境：CMake、Ninja、WCH RISC-V GCC 12.2.0（通过 `WCH_GCC_BIN` 指定，或自动检测本机 MRS 3.1）。根目录执行：

```powershell
python scripts/baseline.py --hw 1.0
python scripts/isp.py check --hw 1.0
python scripts/baseline.py --hw 1.2
python scripts/isp.py check --hw 1.2
```

源码运行上位机与离线回归测试（Python 3.12）：

```powershell
python -m pip install -r software/requirements-build.txt
python -m unittest discover -s tests -p "test_*.py"
python software/gui/app.py
```

## 单芯片双 USB 栈架构

| 角色 | 控制器 | 引脚 | 中断 | 协议栈 | Hub 端口 |
|---|---|---|---|---|---|
| CMSIS-DAP | USBHS | PB6/PB7 | `USBHS_IRQn` (85) | CherryUSB (`usb_dc_usbhs.c`) | Port1 |
| 主控 | USBFS | PA11/PA12 | `USBFS_IRQn` (83) | TinyUSB (`dcd_ch32_usbfs.c`) | Port2 |

## 台架验证摘要

- 已验证：双路 USB 枚举、CAN 500k/1M 双向与 100 Hz～5 kHz 硬件周期发送、RS485 最高 4.5 Mbps 双向、USBFS 只读监测与双进程并发；1 kHz CAN 硬件周期 + 4 Mbps RS485 并发时，主机测得 CAN 周期间隔绝对误差 P99 为 `85 µs`。
- 待验证：独立硬件时间戳、实物拔线、故障总线恢复与 DAP SWD 满载并发。

## 开源协议

本仓库自有代码见 [MIT License](LICENSE)。第三方组件保留各自许可，包括 [PySide6-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets)、Qt、libusb 和 wchisp。
