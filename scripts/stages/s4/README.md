# S4-dev1 · CAN 发送队列

USB 0109。基于 S3-dev2 源码副本应用 queue.patch。发送容量 16（含 3 个邮箱），满时明确拒绝，不覆盖。入队 300 ms 未完成则丢弃等待帧或请求取消硬件发送，实际取消需要等待硬件确认。断开 USB 不等于撤回已入队帧。单帧 0x06 的 ACK 仍然只确认入队。查询 0x0B 返回 0x8B，小端 5I4B 依次为累计入队、硬件完成、拒绝、失败、接收软件队列丢弃、待发总数、容量、历史峰值、在用邮箱。硬件完成不代表接收方应用已收到。

## Python

在 Xhub-tool/sdk 目录使用 XHub(allow_tx=True) 上下文。h.can_queue() 发出查询，后续 h.recv() 读取 CanQueue。h.send_can_stream(frames, depth=4, on_event=events.append) 接受 (标准 ID, bytes) 迭代器，独占收发直到完成，返回最终计数。调用前清空旧回执，禁止并发发送。events 可用有界队列替代，回调应尽快返回。超时或拒绝时停止，不自动补发。旧 send_can()、GUI 单次与周期调试仍使用逐帧回执。

## 结果

DLC 8，ID 0x321，两节点，candleLight 48 MHz。steady.log 中默认深度 4 各 12 秒，500 kbit/s 为 4306 帧/s，1 Mbit/s 为 6212 帧/s。126217 帧全部逐字节一致，无拒绝、缺失、重复、乱序。P99 从主机生成到主机读取对端分别为 0.899 和 0.544 ms。S3-dev2 的 10 秒限速参考为 3495 和 6330 帧/s，方法不同。

1 Mbit/s 深度 8 两轮短测各缺 1 帧。split.log 中独立进程记录，深度 8 和 12 分别少 21 / 69069、105 / 68728。硬件完成数均与发送数一致，缺失发生环节未定位。峰值不作为可靠工作点。下一步用独立总线分析仪同时抓包，并采集对端 FIFO 和 USB 溢出计数。

## 复测

离线运行 python test_queue.py <S4源码>、python rates.py <S4源码>、python pressure.py <RC2源码> <S4源码>。硬件脚本需 gs_usb 0.3.1、libusb-package、pyusb。仅可在原两节点隔离台架运行，追加 --isolated，会真实发送并切换速率。rates_live.py 验证速率，steady.py 验证默认深度，sweep_s4.py 测窗口，split.py 启动独立 receiver.py。异常退出后核对 restored 行。
