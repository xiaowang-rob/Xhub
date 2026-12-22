# S13 · FTDI 与 XHub V1.0 RS485

S5-dev1，8N1，两节点 A/B 隔离台架。新转接器 VID 0403 PID 6014，序列号 <XHUB_FTDI_SERIAL>。Windows 的虚拟串口子设备报代码 28，未分配 COM 口。脚本使用本机 ftd2xx.dll 直连，不修改驱动。

仅限上述台架，退出其他占用设备的程序，XHub 初始为 115200、8N1。使用工程的 Python、pyusb、libusb-package 和 SDK。先运行 python -B rates.py --isolated，再运行 python -B verify.py --isolated。测试会发送二进制数据，结束后两端设置为 115200、8N1，恢复 FTDI 原接收延迟。CAN 未改动，回读 500 kbit/s。

- sweep.log 中 115200、230400、460800、921600、1000000、1500000、2000000 每档双向各 64 字节通过。
- stress.log 在 460800 及以上五档每个方向 32768 字节通过。FTDI 延迟 2 ms 时，8 字节请求和 8 字节回复在 2 Mbps 下约 501 轮/秒。
- fast.log 在 FTDI 延迟 1 ms、256 字节分块、未收字节阈值 512 时出现一次拒绝入队，测试停止该组且未重发。tune.log 对比了五组较小设置。
- verify.log 采用 FTDI 延迟 1 ms，XHub 每次最多发 192 字节，未收到的字节数低于 320 才再提交。此阈值需要测试端反馈，仅用于台架。2 Mbps 下每个方向分别传 524288 字节，FTDI 发 199909 B/s，XHub 发 198506 B/s，无缺失或额外字节。2000 轮 8 字节请求加 8 字节应答平均 1000 轮/秒，P99 为 1.134 ms，包含两端 USB 和 Python 调度。非硬实时，非 Modbus 速率。
