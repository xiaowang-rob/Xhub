# XHub 台架与构建

- 当前硬件 V1.0，固件 [S20-dev1](s20/README.md)。S1～S19 保留各阶段对应的原始实现与结果，部分脚本有旧版 USB 版本检查。
- 从根目录运行 python scripts/baseline.py 只构建并核对固件。python scripts/isp.py check 只检查镜像。烧录另需配套 wchisp 程序与 BOOT 设备。
- 实机脚本仅限隔离台架。不要连接电机或未知节点。先核实 CANH/CANL、A/B 和设备标识，再设置所用环境变量。Windows 本地可建立已忽略的 scripts/bench.local.ps1，用点调用加载。不要在 Python 优化模式下运行。
- XHUB_SERIAL 用于主控，XHUB_CANABLE_SERIAL 用于 CANable，XHUB_FTDI_SERIAL 用于 FTDI。老台架另用 XHUB_DAP_SERIAL、XHUB_UCAN_SERIAL 和 XHUB_CH340_INSTANCE。按实际设备填写，脚本保留标识一致性检查。
- Windows 测试使用 Python 3.12、SDK 可选异步依赖、FTDI D2XX。将 Xhub-tool/sdk 和 scripts/s14 加入 PYTHONPATH。请在独立输出目录运行硬件测试，避免覆盖基线记录。
