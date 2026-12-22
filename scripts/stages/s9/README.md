# S9 · XHub V1.0 三节点实测

S5-dev1，经典 CAN 1 Mbit/s，11 位标准帧，DLC 8。X 为 XHub（0x321），C 为原 candleLight（0x201），U 为新增 UCAN（0x202）。每帧含序号和按来源生成的校验字段。USB 写入成功仅算提交，另核对发送回显、XHub 收到的帧和另一台适配器的独立记录。普通接收节点会参与 CAN ACK。主机观测无法识别所有物理层错误。

## 结果

- tx.log 和 verify.log 中，XHub 队列深度 12 时 4 秒发 34551 帧，10 秒发 86342 帧。两台对端逐帧按序收到。wire.py 按本次实际数据计算帧校验、位填充和帧间隔，估计总线占用分别为 99.94% 和 99.71%。统计窗口包含少量收尾误差，不能外推到任意载荷。
- swap.log 的四轮交叉验证中，XHub 发 97382 帧均由两个对端按序收到。C 提交 7968 帧，其中 776 帧在自身回显、X 和 U 的接收中同时缺失。U 提交 8000 帧，三方记录一致。这把缺口定位到 C 发送路径，尚无法细分 PC、USB 驱动和适配器固件。
- three.log 中，两台对端各以 2000 帧/秒发送 4 秒，XHub 全收 16000 帧。verify.log 的 10 秒复测使用原任务参数，每端目标 2000 帧/秒，C 提交中缺 909 帧，XHub 收到的 38794 帧与两端回显及交叉记录一致。rxmax.log 已将 U 降至 100 帧/秒，两轮 U 各 300 帧均完整。
- high.log 只记录完成的两轮。U 目标 1500 帧/秒时，三方均看到 0x202 的序号 801，校验字段对应 2560。下一轮 U 目标 2000 帧/秒时 USB 写入超时，软件复位未恢复，重插后 replug.log 通过。早期另一次三端并发中也出现异常载荷，测试当时立即中止，未纳入统计。
- compare.log 为两节点同步与异步 USB 对照。两种方式均未消除 C 的发送缺口。ping.log 为 USB 独立回环，21 字节往返分别为每秒 10440 和 10508 次。异步实现仅供实验。当前经典 CAN 测试无需切换 HS，未测 CAN 和 485 同时满载。

## 复测

仅在指定序列号的隔离台架运行，退出 Xhub-tool。依赖 libusb1、pyusb、libusb-package。运行 `python dual.py --isolated 1 smoke` 先测互通。用 tx、receive、observe、multi、verify、rxmax 替换 smoke，第二个参数为每组秒数。UCAN 发送目标上限已改为 100 帧/秒，tx、receive、observe 下不主动发数据。历史高负载参数不再提供。用 `python results.py tx verify rxmax` 查看统计，`python wire.py tx.log verify.log` 计算通过组的负载。原两节点 bench.py 和 peer.py 仅在只接原 candleLight 时使用。日志最后的 restored 为 XHub 配置回读。
receive.log 中 U 仅旁路接收，C 目标为 5000、6500、8000 帧/秒，各 3 秒。C 回显、X 和 U 的收包均逐序号一致，分别为 14428、10889、12010 帧。单独提高提交频率没有提高有效吞吐，未测出 XHub 接收上限。
