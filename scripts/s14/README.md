# S14-dev1 · XHub V1.0 高速 RS485

基于 S5-dev1 源码副本应用 s14.patch。主频 144 MHz，PCLK1 72 MHz，USB FS 使用三分频，DAP 时钟常量同步。USART3 的 BRR 取 18、17、16，分别对应 4M、约 4.235294M、4.5M。16 是当前驱动允许的最小分频。板端 RX DMA 4 KiB，TX 2 KiB。USB 010b，固件 SHA256 为 1AC4A32B98F29F03D5E2B1ED7301338653A206228B7937B5EE327E2F82C1DF82。

只在原 FTDI <XHUB_FTDI_SERIAL> 与 XHub <XHUB_SERIAL> 两端隔离台架运行。Windows D2XX、pyusb、libusb-package，初始串口 115200、8N1。运行 python -B sweep.py --isolated 检查短包，再用 verify.py 和 repeat.py 代替 sweep.py。逐条确认日志中的 ok、cycles、extra、restored。结束后两端恢复 115200，FTDI 延迟恢复原值。FT 表示 FTDI 发给 XHub，X 为反向。Windows 设备管理器的 FTDI 虚拟串口仍缺驱动，测试用直连库。

verify.log 与 repeat.log 中 4M 和 4.5M 各方向各 4 次 1 MiB，全部逐字节通过。XHub 发送使用每组 3 个 249 字节块，在途阈值 960 字节，依赖测试端反馈。4M 的 XHub 发送约 398.6 kB/s、接收约 399.4 kB/s。4.5M 发送约 447 kB/s，接收约 456 kB/s。FTDI 发送吞吐偏高，不能由请求值确定实际物理位宽，未用示波器核验。建议先用 4M。短包用固定尾字节 B 触发 FTDI 上送，8 字节请求及 8 字节应答，5000 轮分别为 2741 和 2717 Hz。此频率依赖报文和对端，不能外推为通用协议保证。

CAN 九档配置回读通过。首次 10 kbit/s 静默回环返回 05，在内部轮询期限内未观察到完成。silent.log 为九档配置和 250k、500k、800k、1M 回环复测。未进行外部 CAN 压测及 DAP 下载回归，DAP 已枚举。测试结束 CAN 恢复 500 kbit/s。
