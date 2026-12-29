# S16 · V1.0 双总线并发

S14-dev1（USB 010b）保持不变。仅在已确认的隔离台架运行，XHub <XHUB_SERIAL>、CANable <XHUB_CANABLE_SERIAL>、FTDI <XHUB_FTDI_SERIAL>。首次预检出现 XHub 收回本机 0x321、CANable 异常帧，500k 和 1M 均可见。两端断电重启后通过，原因未确定。见 probe.log、half.log、cold.log。

## 实测

CAN 1 Mbps，经典标准帧 8 字节，XHub 发 0x321，CANable 发 0x201。目标为每方向分别发送，实际帧率按提交数除以计划秒数计算。RX、TX 均以 XHub 为参照。P99 是同机进程提交至另一端主机收到的单向延迟，含 USB 和系统调度。RS485 8N1，按块交替换向，统计双向有效字节总和除以实际时长。CPU 为 XHub 测试进程相对单核时间，含轮询和 FTDI，不含 CANable 子进程。完整性检查覆盖 CAN 序号、载荷、回显、硬件完成计数和每个 485 数据块逐字节比对。通过仅指数据完整性，不保证达到目标帧率或截止时间。

|日志|秒|485 bps|目标/方向|实收/实发 fps|CAN RX/TX P99 ms|485 kB/s|CPU %|完整|
|---|---:|---:|---:|---:|---:|---:|---:|---|
|[rsbase2](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/rsbase2.log) both|4|4000000|0|0.0/0.0|None/None|344.7|71.6|True|
|[quick](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/quick.log) both|1.5|1000000|1000|1000.0/694.7|4.941/30.183|86.1|60.1|True|
|[quick](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/quick.log) both|1.5|2000000|1000|1000.7/668.7|4.733/33.379|163.5|69.0|True|
|[quick](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/quick.log) both|1.5|4000000|1000|1000.0/676.0|4.525/36.223|291.2|79.2|True|
|[alt](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/alt.log) rx|2|4000000|1000|1000.0/512.5|3.24/26.234|372.3|69.6|True|
|[alt](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/alt.log) tx|2|4000000|1000|1000.0/1000.0|1.148/2.011|244.3|117.0|True|
|[short](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/short.log) tx|2|4000000|1000|1000.0/1000.0|0.743/1.465|199.9|107.8|True|
|[short](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/short.log) rx|2|4000000|1000|1000.0/1000.0|1.95/0.358|224.8|37.5|True|
|[matrix](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/matrix.log) both|4|0|1000|1000.0/999.5|0.376/0.341|0.0|17.9|True|
|[matrix](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/matrix.log) both|4|115200|1000|1000.0/1000.0|0.45/0.613|11.1|78.4|True|
|[matrix](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/matrix.log) both|4|1000000|1000|1000.0/1000.0|1.314/0.69|66.3|76.1|True|
|[matrix](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/matrix.log) both|4|2000000|1000|1000.0/1000.0|1.271/1.056|132.2|85.5|True|
|[matrix](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/matrix.log) both|4|4000000|1000|998.8/991.8|3.365/1.761|208.2|75.8|True|
|[long](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/long.log) both|60|4000000|1000|999.5/999.3|1.965/1.714|208.5|83.1|True|
|[stress](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/stress.log) both|4|4000000|1500|1500.0/1499.8|1.909/1.705|210.2|89.0|True|
|[stress](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/stress.log) both|4|4000000|2000|2000.0/1998.0|1.86/1.71|216.0|97.6|True|
|[stress](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/stress.log) both|4|4000000|2500|2499.8/2468.2|1.831/1.743|214.1|98.0|True|
|[stress](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/stress.log) both|4|4000000|3000|2998.8/2789.5|1.965/1.773|208.6|88.7|False|
|[repeat](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/repeat.log) both|4|4000000|3000|3000.0/2807.8|1.829/1.747|211.0|93.0|True|
|[repeat](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/repeat.log) both|4|4000000|3000|2999.8/2815.5|1.759/1.779|212.7|87.1|False|
|[repeat](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s16/repeat.log) both|4|4000000|3000|3000.0/2823.2|1.75/1.761|215.5|89.0|True|

## 关键发现

- long.log 每方向目标 1000 帧/秒，60 秒内 119925 个 CAN 帧及 12510400 字节 RS485 全部核对通过，最长 CAN 延迟 21.75 ms。每方向目标 3000 的四轮中，两轮 CANable 少 1、7 个发送回显，接收端均收齐，所以完整性标记为 False，不能算总线丢帧。XHub 实发约 2790～2823 帧/秒。
- rsbase.log 初版忙轮询在单路测试中超时，改成接收方向短时等待后 rsbase2.log 通过。

- scan.log 的宽窗口在 1 Mbps 收到 485 入队拒绝。随后每批最多 747 B，等待 FTDI 收齐再继续。该机制依赖台架对端可观测，不可直接作为通用 SDK 流控。
- quick.log 每次换向前连续传输约 40 ms 的数据。4 Mbps 时每块 16000 B，CAN TX P99 超过 36 ms。split.log 单独 FTDI 连续发时一次只收到 11904/16000 B，缺口恰为 4096 B，与 RX DMA 环大小相同。固件读写位置相等时判空，存在整圈漏检风险，尚未证明根因。alt.log 改用异步 USB 短测仍有明显延迟。
- matrix.log 改为每块 max(128, 波特率 × 0.0002) 字节。短块显著改善 CAN 发送延迟，但牺牲 485 吞吐。两路都未证明可同时跑满。下一步先加 DMA 回绕计数、溢出计数、CAN 等待时间和 USB 队列水位，复测后再判断是否需要 HS。未使用 DAP 并发或电机模式。

## 复测

Windows Python、D2XX、libusb1、pyusb、libusb-package。将 Xhub-tool/sdk 和 scripts/s14 加入 PYTHONPATH。仅在相同隔离台架且初始 485 为 115200 8N1 时执行 python -B short.py --isolated scan，换为 long 可做 60 秒复测，stress 为逐档加压。mix.py --isolated quick 为大块对照。summary.py 汇总当前目录日志。中途异常请检查 restored 行和对端状态。
