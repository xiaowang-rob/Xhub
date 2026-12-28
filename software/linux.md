# Ubuntu 上手指南

USB 主控可直接用 Python SDK 或图形工具。普通使用无需 SocketCAN、串口号或 BOOT。软件包里的 Windows EXE 和固件页的 wchisp.exe 不适用于 Linux。已刷好固件的板子直接接 USB 数据线。

## 1. 下载与检查

在 Ubuntu 桌面终端执行。已有仓库时进入仓库目录执行 `git pull --ff-only`，跳过克隆。

```bash
sudo apt update
sudo apt install git python3-venv libusb-1.0-0 usbutils libxcb-cursor0
git clone https://github.com/xiaowang-rob/Xhub.git
cd Xhub
lsusb -d 1209:0001
```

即使 lsusb 显示 Generic pid.codes Test PID，也可以用 `lsusb -vd 1209:0001 2>/dev/null | grep iProduct` 核对 XHub-Core。没有输出时先换数据线、松开 BOOT 并重新上电。CMSIS-DAP、CH343 和 CAN/RS485 主控是不同的 USB 设备。

## 2. 只给当前桌面用户开放主控

在仓库根目录执行一次。规则同时检查厂商名、产品名、VID 和 PID，不修改 DAP、串口或 BOOT 的权限。

```bash
cat software/70-xhub.rules
sudo install -m 0644 software/70-xhub.rules /etc/udev/rules.d/70-xhub.rules
sudo udevadm control --reload-rules
```

拔插 XHub 后再启动程序。不要用 sudo 运行上位机或 pip。若仍报 Access denied，检查当前账号是否为该电脑的活动桌面用户。纯 SSH 无桌面环境需要管理员另行授予该设备的读写权限。

## 3. 选择运行方式

**桌面工具**。在笔记本本地桌面终端、仓库根目录运行。首次联网安装依赖，后续使用同一虚拟环境。

```bash
bash software/run_linux.sh
```

点击「连接设备」。看到 CAN 500 kbit/s、RS485 115200 8N1 等当前配置就可以做 [双向收发验证](使用说明.md)。若 Python 版本没有对应的 PySide6 轮子，可指定已安装的 Python 3.12，在首次创建环境前运行 `PYTHON_BIN=python3.12 bash software/run_linux.sh`。

**只用 SDK**。在仓库根目录执行。如果上面已创建环境，直接执行最后一行。运行前断开上位机。

```bash
python3 -m venv software/.venv-linux
software/.venv-linux/bin/python -m pip install -r software/sdk/requirements.txt
software/.venv-linux/bin/python software/sdk/first_connection.py
```

看到 BusConfig 说明主控配置可读。示例不发送 CAN 或 RS485 数据，60 秒后自动退出，也可按 Ctrl+C。此期间可另开终端启动 GUI 测试只读监测。若需对接 ROS 2 或 vcan，见 [SDK 说明](README.md)。
