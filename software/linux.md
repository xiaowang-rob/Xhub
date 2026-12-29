# Ubuntu 上使用 XHub

已刷好固件的板子用 USB 数据线接电脑，**不用按 BOOT**。第一次只接一块 XHub，外供口保持空载。仅检查连接时无需 CAN 或 RS485 对端。

**首次使用请依次完成 1～3，再选上位机或 SDK。** 能在 `lsusb` 看到设备，只说明系统识别到了硬件。即使只查看数据，当前用户也需要主控 USB 的读写权限。已经配好权限的用户可直接跳到 [启动上位机](#gui)。

## 1. 安装依赖，获取最新源码

在 Ubuntu 桌面的终端执行。以下命令适用于 Ubuntu 26.04。请使用 GitHub 的 **main 分支**，早期发布标签可能缺少权限规则和示例。Windows 免安装包及其烧录程序仅供 Windows 使用。

```bash
sudo apt update
sudo apt install git python3-venv libusb-1.0-0 usbutils libxcb-cursor0
```

首次下载时执行以下命令。已有仓库请跳过这段，在原仓库根目录执行 `git pull --ff-only`。

```bash
mkdir -p ~/github
cd ~/github
git clone https://github.com/xiaowang-rob/Xhub.git
cd Xhub
```

后续命令都从仓库根目录执行。新开终端时先执行 `cd ~/github/Xhub`，若克隆到别处请换成实际路径。

## 2. 检查 USB 并安装权限规则

```bash
lsusb -d 1209:0001
```

看到 `ID 1209:0001` 即可继续。名称可能显示为 `Generic pid.codes Test PID`。没有输出时，松开 BOOT，换一根支持数据传输的线直连电脑后重试。只看到 CMSIS-DAP 或 CH343 时，主控接口仍未确认。

**每台电脑首次使用时安装一次**。关闭正在连接 XHub 的程序，执行以下命令。规则同时核对厂商名 XHub、产品名 XHub-Core、VID 和 PID，授权给活动桌面用户，不修改串口、DAP 或 BOOT 权限。

```bash
cat software/70-xhub.rules
sudo install -m 0644 software/70-xhub.rules /etc/udev/rules.d/70-xhub.rules
sudo udevadm control --reload-rules
```

**现在拔下 XHub 再插回。** 如果不方便拔插，可在板子已连接时改用以下命令让系统重新应用规则。

```bash
sudo udevadm trigger --action=add --subsystem-match=usb --attr-match=idVendor=1209 --attr-match=idProduct=0001
sudo udevadm settle
```

## 3. 确认当前账号能读写

用准备运行工具的普通用户执行，不加 sudo。每次拔插后设备编号可能变化，下面的命令会重新查找。

```bash
node=$(lsusb -d 1209:0001 | awk 'NR==1 {sub(/:$/, "", $4); print "/dev/bus/usb/" $2 "/" $4}')
if [ -z "$node" ]; then
    echo "未识别主控，请检查数据线和 BOOT 状态"
elif [ -r "$node" ] && [ -w "$node" ]; then
    echo "USB 读写权限正常 $node"
else
    echo "USB 权限不足 $node，请检查第 2 步和当前桌面账号"
fi
```

看到 **USB 读写权限正常** 再继续。不要用 sudo 启动上位机或安装 Python 包。只通过 SSH 登录、没有活动桌面的机器需要管理员另行为运行账号分配设备权限。

<a id="gui"></a>
## 4A. 启动上位机

在本机桌面终端运行。首次启动自动创建 `software/.venv-linux` 并联网安装依赖，以后仍用同一命令。

```bash
bash software/run_linux.sh
```

点右上角「连接设备」。正常时顶部显示「已连接」和固件版本。刚上电时 CAN 页显示 **500 kbit/s**，RS485 页显示 **115200 8N1**。没有对端时表格为空是正常的。接下来可按 [CAN / RS485 双向收发示例](使用说明.md) 验证。

## 4B. 单独运行 Python SDK

如果已成功运行过上位机，先点「断开连接」，直接执行本节最后一条命令。只用 SDK 的用户先执行下面两条，无需安装图形依赖。

```bash
python3 -m venv software/.venv-linux
software/.venv-linux/bin/python -m pip install -r software/sdk/requirements.txt
```

```bash
software/.venv-linux/bin/python software/sdk/first_connection.py
```

看到 `BusConfig`、`status=0` 和两路速率表示主控握手成功。v1.0.2 对应 `USB 010f`，v1.2.3 对应 `USB 0123`。旧版 v1.0.1 和 v1.2.2 分别为 `010e`、`0122`。示例不向总线发帧，60 秒后退出，也可以按 Ctrl+C。

**SDK 控制时看数据**。先完成上位机首次安装，再在终端 A 运行上述示例。在终端 B 进入同一仓库，运行 `bash software/run_linux.sh` 并点「连接设备」。看到「只读监测」且发送、改速按钮禁用即为正常。SDK 退出后监测自动断开，手动重连可恢复独立调试。更多接口见 [SDK 文档](README.md)。

## 遇到问题

| 现象 | 处理方法 |
|---|---|
| `The device has no langid`、`Errno 13`、`Access denied` 或 USB 权限不足 | 先执行第 3 步。若权限不足，检查第 2 步是否执行完整，尤其是重新插拔或触发规则。确认是当前活动桌面账号。 |
| 找不到 `70-xhub.rules` 或 `run_linux.sh` | 在仓库根目录检查 `git status -sb`，确认已更新 main 分支。 |
| 上位机显示「只读监测」，无法发送 | 已有程序控制设备。仅观察时保持现状。若要独立调试，先让控制程序正常退出，再手动重连。 |
| SDK 提示「控制接口已被其他进程占用」 | 已有上位机或脚本控制设备。先检查正在运行的任务，待它正常结束或断开后再启动 SDK。无需重装驱动。 |
| SSH 终端无法打开图形窗口 | 在笔记本桌面终端启动 GUI。仅验证 USB 时可在有设备权限的 SSH 会话运行 SDK。 |
| 连接成功但没有 RX | 检查对端是否发帧、双方速率和接线。CAN 与 RS485 走 USB 主控，无需选择 CH343 串口或创建 can0。 |

实测环境为 Ubuntu 26.04.1、Wayland、Python 3.14.4、硬件 v1.0 和固件 v1.0.1。已验证 GUI 连接、SDK 配置回读、同步和异步监测及重连。本次 Linux 验证未测试总线带载收发。
