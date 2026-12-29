# S17-dev1 · XHub V1.0 双总线调度

已烧录并校验，USB 010c。沿用 S14-dev1 144 MHz 与 USB FS，DAPLink 枚举正常，未做 SWD 并发测试。固件 [S17](../../../versions.json) SHA256 为 5706EC729D5C05F194CBE98AA94707244E0C68190452A78B076381B6AC27BE77。保留 本地 S14 回退镜像 和 Xhub-tool-pre-S17.exe。基于 S14 源码应用 s17.patch，Release 占用 Flash 61032 B、RAM 56168 B，尚无运行栈峰值测量。版本和协议兼容改动已同步到 SDK 和 Xhub-tool.exe。

## 变化

- RS485 RX DMA 由 4096 扩至 8192 字节。DMA1 通道 3 传输完成中断累计回绕，按无符号差计算未读量。复制后重读位置，丢弃可能已被覆盖的前缀。要求每圈至少服务一次 DMA 完成中断，4.5 Mbps 下每圈约 18.2 ms。
- CAN 优先于 485 进入 USB 上报队列，两种上报均保留 542 B 命令回复空间，降低连续接收时 USB OUT 的阻塞。尚未增加独立 USB 端点或修改 DAP 通道。
- 新命令 0x0D，回复 0x8D，6 个小端 uint32。SDK 的 rs485_diagnostics() 发起查询，recv() 获取 Rs485Diagnostics。依次为累计回绕、检测到覆盖的次数、覆盖字节、未读峰值、发送拒绝字节、当前 TX 空闲字节。比较相邻快照的增量，计数跨测试保留，复位清零。TX 空闲为瞬时值。
- model.py 是边界模型检查。52 项 Python 测试和离屏界面测试通过。打包日志含可选模块与本机另一套 libusb 依赖告警，已确认打包清单包含 libusb_package 自带 DLL。未实测打包版 GUI 连接。

## 实机结果

沿用 [S16 台架](../s16/README.md)。1 Mbps 经典 CAN 双向，RX/TX 以 XHub 为准。CAN 帧率按实收、实发除计划秒数，延迟为主机端到端。485 吞吐为双向有效字节合计除实测时间，单位十进制 kB/s。完整检查包含 CANable 回显。quick 与 bulk 使用约 40 ms 的数据块，scan、long 和 stress 为约 2 ms 的短块，最低 128 B。sustain 为每次 16000 字节的连续接收，块间仍有主机等待。

|日志|秒|485 bps|CAN 每方向目标|CAN RX/TX fps|P99 ms RX/TX|485 kB/s|少回显|完整检查|
|---|---:|---:|---:|---:|---:|---:|---:|---|
|[bulk](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/bulk.log) rx|5|4000000|1000|1000.0/1000.0|3.612/0.407|370.7|0|True|
|[bulk](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/bulk.log) tx|5|4000000|1000|1000.0/995.0|2.724/3.484|224.2|0|True|
|[bulk](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/bulk.log) both|5|4000000|1000|998.4/997.2|3.672/2.504|289.9|0|True|
|[quick](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/quick.log) both|1.5|1000000|1000|1000.0/999.3|4.085/1.582|87.1|0|True|
|[quick](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/quick.log) both|1.5|2000000|1000|1000.0/998.7|3.536/2.907|160.9|0|True|
|[quick](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/quick.log) both|1.5|4000000|1000|999.3/993.3|3.597/3.013|286.5|0|True|
|[scan](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/scan.log) both|4|0|1000|1000.0/999.8|0.312/0.363|0.0|0|True|
|[scan](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/scan.log) both|4|115200|1000|999.2/998.8|1.419/1.146|11.1|0|True|
|[scan](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/scan.log) both|4|1000000|1000|1000.0/1000.0|2.017/1.211|66.9|0|True|
|[scan](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/scan.log) both|4|2000000|1000|1000.0/1000.0|1.521/1.289|132.4|0|True|
|[scan](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/scan.log) both|4|4000000|1000|998.8/999.0|2.163/2.15|205.3|0|True|
|[long](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/long.log) both|60|4000000|1000|999.8/999.4|1.921/1.848|209.0|2|False|
|[stress](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/stress.log) both|4|4000000|1500|1498.2/1488.8|2.318/1.794|212.1|0|True|
|[stress](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/stress.log) both|4|4000000|2000|2000.0/1956.5|2.033/2.198|209.2|0|True|
|[stress](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/stress.log) both|4|4000000|2500|2494.8/2339.2|2.63/2.271|206.7|0|True|
|[stress](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/stress.log) both|4|4000000|3000|3000.0/2566.5|2.863/2.631|206.1|7|False|
|[sustain](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/sustain.log) rx|60|4000000|1000|999.6/998.8|3.618/0.419|369.7|0|True|

## 结论与限制

- sustain 60 秒收到 22192000 B，119901 帧 CAN 全部匹配，CANable 回显齐全，DMA 新增 2709 圈且覆盖计数未增加。
- quick 4 Mbps 相比 S16，CAN TX P99 从 36.223 降到 3.013 ms，485 吞吐从 291.2 降到 286.5 kB/s。短块 long 的 TX P99 从 1.714 升至 1.848 ms。目标每方向 3000 帧/秒时，XHub 实发约 2567 帧/秒，低于 S16 首轮约 2790。不能认定所有负载均改善。
- 60 秒短块并发中两端 119951 帧均收齐，485 双向 12538400 字节逐字节匹配。CANable 少 2 条发送回显，最高负载短测少 7 条，两轮完整检查未通过。未验证严格 1 ms 截止时间保证。
- [故意停止 USB 读取](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s17/overrun.log) 时发送 32768 B，收到 8872 B，覆盖计数增加 23896 B，首段与末尾 8192 B 均匹配，恢复后 512 B 无误。此后诊断的历史溢出 1 次来自该注入。
- 后续优先做 USB 分批调度和主机 CPU 对照，再决定 HS。通用 485 透传保持默认，电机特殊模式暂缓。

## 复测

Windows Python 环境同 S16，PYTHONPATH 加入 Xhub-tool/sdk 与 scripts/s14。仅在 指定 XHub、原 CANable 和 FTDI 的隔离台架上运行 python -B bench.py --isolated quick。可替换为 bulk、scan、long、stress、sustain。overrun.py --isolated 为有意暂停接收的独立实验，不能接实际设备。
