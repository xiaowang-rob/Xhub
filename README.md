# XHub

一根 USB 数据线连接电脑，在同一块板上调试 MCU、收发经典 CAN 和 RS485。可以用 **Xhub-tool** 看报文和频率，也可以用 **Python SDK** 控制设备，同时打开上位机只读监测。

**[下载 Windows x64 免安装包](https://github.com/xiaowang-rob/Xhub/releases/download/v1.2.5/Xhub-v1.2.5-win64.zip)** · **[Ubuntu 安装](software/linux.md)** · [第一次收发](software/使用说明.md) · [Python SDK](software/README.md) · [版本记录](CHANGELOG.md)

![Xhub-tool 按 ID 汇总四组 CAN 帧，显示载荷、周期、频率和累计计数](media/monitor.png)

*只读监测示例，使用模拟数据。四个 ID 分别以 5、10、20、50 Hz 入队。*

## 拿到板子后

预烧录的板子可以直接使用。**首次上电请保持外供口空载**，无故障时固件会开启外供。先用能传数据的 USB 线连接一块 XHub，无需按 BOOT。

| 系统 | 第一次启动 |
| --- | --- |
| Windows 10 / 11 x64 | 在 [Releases](https://github.com/xiaowang-rob/Xhub/releases/tag/v1.2.5) 下载 `Xhub-v1.2.5-win64.zip`，完整解压后运行 `Xhub-tool-v1.2.5.exe`。无需 Python。保留同目录的 `wchisp.exe` 供升级使用。 |
| Ubuntu 桌面 | 按 [Linux 指南](software/linux.md) 从 main 获取源码，安装 USB 权限规则，确认当前账号可读写后，在仓库根目录执行 `bash software/run_linux.sh`。 |

点击 **连接设备**。顶部应显示固件版本。刚上电时 CAN 页通常显示 **500 kbit/s**，RS485 页显示 **115200 8N1**。即使没有对端，也能通过读取配置检查 USB 连接。验证实际收发需要第二个节点。

## 选一个任务

| 任务 | 用法 |
| --- | --- |
| [CAN 双向收发](software/使用说明.md#can-双向验证) | CANH 对 CANH、CANL 对 CANL，两端速率一致。支持经典 CAN，最高 1 Mbit/s，标准帧、扩展帧及远程帧双向收发，数据最多 8 字节。不支持 CAN FD。 |
| [RS485 与 Modbus](software/使用说明.md#rs485-双向验证) | A 对 A、B 对 B，先用 115200 8N1 双向验证。支持 HEX、UTF-8、Modbus RTU 和 ASCII。最高可选 4.5 Mbps，需对端与线路支持。 |
| [SDK 控制与只读监测](software/README.md#sdk-控制与上位机监测) | 先运行 [只读示例](software/sdk/first_connection.py)，再连接上位机。监测时发送、改速和烧录禁用。SDK 退出后手动重连即可独立调试。 |
| [ROS 2 与 Linux vcan](software/README.md#ros-2-直连) | 可直接使用 USB SDK，也提供 ROS 2 节点和可选的 vcan 桥接。 |
| 调试目标 MCU | 在开发工具中选择 CMSIS-DAP / SWD。独立的 CH343 串口用于 TTL，CAN 和 RS485 无需选择 COM 口。 |

**怎样判断发送成功？** TX 表示固件已接受报文。核对对端收到的 ID 和数据，或检查应答。监测允许丢帧，Hz 根据主机事件估算。需要低抖动时可断开监测。

## 更新与兼容性

Windows 版从 v1.2.4 起支持在线更新工具。更早的版本需先手动下载一次。上位机更新不会自动烧录。从 v1.2.5 起，连接设备并进入「固件」页即可单独检查、下载和校验对应板号的固件。扩展帧与远程帧发送需配套下表固件，旧固件仍可收扩展帧、发标准数据帧。[升级步骤和对测方法](software/使用说明.md) · [测试范围与待验证项](docs/can-classic.md)

## 固件和板号

| PCB 丝印 | 固件文件 | USB 版本 | 上位机 |
| --- | --- | --- | --- |
| v1.0 维护版 | `Xhub-Firmware-v1.0.2.bin` | `010f` | v1.2.5 |
| v1.2 研发版 | `Xhub-Firmware-v1.2.3.bin` | `0123` | v1.2.5 |

**两版严禁混刷。** 两板使用同款 MCU，BOOT 设备 UID 无法识别 PCB 版本。界面显示的是当前固件的目标板号。请先查看实板丝印，无法确认时保留现有固件。v1.0 使用 PC12 控制 RS485 方向，v1.2 使用该引脚检测 Type-C 声明档位。

[Windows 升级与恢复](software/使用说明.md#update) · [镜像 SHA-256 与旧版本映射](versions.json) · [板级差异与测试记录](docs/hw-v1.2.md)

## 常见问题

- **Linux 能看到设备，连接报 no langid 或 Access denied**　按 [USB 权限检查](software/linux.md#3-确认当前账号能读写) 确认当前账号有读写权限。安装规则后要重新插拔或触发规则。
- **只能监测，不能发送**　检查 SDK 或其他控制程序是否正在使用设备。正常退出控制程序后再连接。
- **Windows 只看到串口或调试器**　换数据线直连，检查设备管理器中 XHub 主控的 WinUSB 接口。保留 CMSIS-DAP 驱动。
- **固件页面找不到设备**　该页只列出 BOOT 设备。正常运行时请从 CAN 或 RS485 页连接。

仍有问题可 [提交 Issue](https://github.com/xiaowang-rob/Xhub/issues/new/choose)，请附板号、版本、系统、现象和复现步骤，遮挡设备 UID 与私人路径。

## 开发与公开范围

仓库提供 [固件源码](firmware/)、[PySide6 上位机](software/gui/)、[Python SDK](software/sdk/)、[ROS 2 示例](software/ros2/)、[测试](tests/) 和 [硬件资料索引](hardware/README.md)。目前未提供可直接投产的 EDA 工程、完整原理图、Gerber 或 BOM。

[构建与贡献](CONTRIBUTING.md) · [台架与历史数据](scripts/README.md) · [测试边界](docs/ROADMAP.md) · [项目许可](LICENSE)

XHub 自有代码采用 MIT 许可。第三方源码和随程序分发的依赖保留各自许可，详见 [第三方组件](CONTRIBUTING.md#第三方组件)。
