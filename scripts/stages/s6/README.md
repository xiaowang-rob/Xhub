# S6 · XHub V1.0 双向 CAN 验证

仅用于指定序列号的 XHub S5-dev1 与 candleLight 隔离两节点。关闭上位机，CAN 1 Mbit/s，标准帧 DLC 8，0x321 从 XHub 发出，0x201 从对端发出。依赖 libusb1、gs_usb、pyusb、libusb-package。

- `python duplex_check.py --isolated 8` 分别让对端尝试每秒 500、1000 帧。加 `--rx-only` 关闭 XHub 应用层发送。加 `--one-shot` 切换对端单次发送及固定回显编号。
- `python latency.py --isolated 3` 比较周期生成器的两种提交粒度。P99 从生成数据到对端主机采集，单位 ms，含系统调度和 USB。100 Hz 下由 20.758 降至 0.432。更高频率组出现回显缺口，不能作为双向通过结果。
- `python recovery.py --isolated` 暂停对端应答。1 帧与 16 帧分别于 301.82 和 304.8 ms 清空，恢复后各双向 200 帧通过。

normal.log 为正常模式各 20 秒，XHub 发出 233169 帧全部按序收到。sustained.log 为早期高负载探索，8535 帧/秒一组记录到 4 次序号倒退，未通过。早期 sustained 和 latency 的 rx.miss 相对回显计算，必须另查 sent 和 confirmed 差值。

duplex_check 按全部提交序号判定，rx.echo_count 为实际回显数，matches_echo 比对接收和回显的完整序列。checked.log 正常重发和 strict.log 单次发送均有缺口，接收与回显逐帧一致。rxonly.log 仅接收时 9000 帧全部按序收到。没有独立总线采样，无法判定缺帧发生在哪个环节。
