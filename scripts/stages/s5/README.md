# S5-dev1 · V1.0 接收队列

在 S4-dev1 副本上应用 rx.patch。USB 010a，CAN 接收环形队列可用容量 511 帧。0x0C 查询，0x8C 返回 <IIIHHHH>，分别是累计入队、软件队列累计丢弃、硬件 FIFO 溢出事件、当前深度、可用容量、峰值、保留。SDK 用 h.can_rx_stats() 请求并通过 h.recv() 获取 CanRxStats。溢出事件不能直接换算成丢失帧数。

S4 基线见 stall_s4.log。1 Mbit/s、约 3000 帧/s、标准帧 DLC 8。人为暂停主机 USB 读取 20、50、100、150、200 ms 分别少收 0、20、168、317、467 帧，与板端软件丢弃增量逐项吻合。此前累计值不用于判定。tx.log 是独立采集对照，rx_paced.log 是反向测试，只有获得发送回显的序号用于对比接收端，不能用提交速率推算上限。

仅在原序列号的隔离双节点台架运行。安装 libusb1 3.4.0、gs_usb 0.3.1、pyusb 和 libusb-package。运行 python stall.py --isolated 复测停读，python rx_paced.py --isolated 测接收，python tx.py --isolated 测发送。测试实际发送 CAN 帧并切换速率，完成后检查 restored 行。离线运行 python test_rx.py <S5源码目录> 以及 python pressure.py <RC2源码目录> <S5源码目录>。
