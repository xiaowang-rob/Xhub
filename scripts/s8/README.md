# S8 · CAN 请求应答与分段计时

使用 XHub V1.0 S5-dev1 与 candleLight 隔离双节点，1 Mbit/s、标准帧、DLC 8。关闭上位机，仅在指定序列号的隔离台架运行。依赖 libusb1、pyusb、libusb-package。所有脚本在退出时尝试恢复 CAN 速率。

- `python bench8.py --isolated 8 absolute spin fast` 对应 cpu.log。absolute 按绝对时间休眠，spin 在收到上一轮回复后忙等到下一周期，fast 收到回复即发。默认超时 50 ms。以序号和校验数据核对每次收发，另查板端完成计数、溢出、主机丢弃及 CANable 回显。
- `python free.py --isolated 4 free 1000000` 对应 free.log。对端并发读取深度 32、4、4、32，反向提交分别缺 574、332、244、356 帧，XHub 收到的序号均与回显一致。正向 96234 帧无缺失。没有独立监听无法判定哪一端造成缺口。
- 数组依次记录中位数、P99、最大值（毫秒）和超过 1 ms 的次数。period 为实际发起间隔，rtt 从调用前至应用收到结果。cpu_core_pct 为 XHub 测试进程占一个逻辑核的比例，不含对端。first.log 和 absolute.log 是早期对照，未采集 CPU。
- dispatch 为调用至发送线程开始写，outbound 至对端接收回调，peer 至对端调用写入，inbound 至 XHub 发布接收事件，delivery 至应用返回。跨设备段含 USB、固件、CAN 传输及主机调度。计时基于同一台主机的 perf_counter。
长测 spin30.log 使用 python bench8.py --isolated 30 spin，29855 轮完整通过，平均 995 轮/秒，往返 P99 0.7203 ms，最大 12.5319 ms，82 轮超过 1 ms。进程占一个逻辑核的 52.3%。不保证实时截止时间。
