# S19 · CAN 发送节奏与主机排队

Windows Python 3.12、V1.0、S17-dev1、S18 异步 SDK。CAN 1 Mbps 标准帧 8 字节，XHub 发 0x321，CANable 发 0x201。RS485 4 Mbps，FTDI 与 XHub 每 800 字节换向一次。CANable 只接收时仍参与 CAN 硬件应答。未连接电机，未修改固件或 GUI。

## SDK

在 Xhub-tool/sdk 下导入 xhub_timing.CanPacer。单线程使用，poll() 只返回应处理的时刻或 None，不发送命令。用 perf_counter 的同一时基。调用前确认通道有余量，并在返回后使用新数据。max_lag 默认 0，错过完整周期时跳过并累计 skipped。max_lag=1 仅用于允许突发的流量测试，可能紧邻提交两次。不会改变已排队的报文。实际提交仍应单独限制 TTL 和在途数。

```python
from xhub_timing import CanPacer
pacer = CanPacer(1000)
# 在现有事件循环内，准备好提交新数据时调用
scheduled = pacer.poll()
if scheduled is not None:
    print(scheduled, pacer.skipped)
```

## 实测

[全量表](metrics.csv) 包含筛查和异常轮次。下表的 P99 从本机准备提交 CAN 到 CANable 进程收到帧。接收和发送方向均以 XHub 为准。调度器跳过的周期不计入已发帧。通过标记仅指序号、回显、完成计数、485 内容、覆盖和拒绝增量检查，不保证达到目标。

|日志|秒|TX/RX 目标 fps|TX/RX 实收帧|跳过|TX P99 ms|间隔 P99 ms|485 kB/s|CPU 单核 %|检查|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
|[fresh](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s19/fresh.log)|4|1000/0|3999/0|1|0.442|1.250|225.7|36.2|True|
|[fresh](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s19/fresh.log)|4|3000/0|7427/0|4572|0.84|0.696|222.6|44.5|True|
|[lag](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s19/lag.log)|4|1000/0|4000/0|0|0.404|1.244|228.6|29.7|True|
|[lag](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s19/lag.log)|4|3000/0|11911/0|88|0.922|0.672|217.8|55.5|True|
|[steady](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s19/steady.log)|60|1000/0|59974/0|26|0.431|1.269|225.9|29.9|True|
|[duplex](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s19/duplex.log)|4|1000/1000|4000/4001|0|0.497|1.361|212.4|38.9|True|
|[duplex](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s19/duplex.log)|4|3000/1000|7408/4000|4590|0.826|0.741|218.8|44.8|True|
|[duplexlag](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s19/duplexlag.log)|4|1000/1000|3999/3999|1|0.62|1.376|217.0|47.6|True|
|[duplexlag](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s19/duplexlag.log)|4|3000/1000|11841/3992|159|1.007|0.744|212.3|61.6|True|
|[final](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s19/final.log)|60|1000/1000|59979/59995|21|0.454|1.323|216.5|41.5|True|

## 定位结论

- final 双向 60 秒，XHub 发 59979 帧，收 59995 帧，回显齐全。485 交替传输 13008800 字节，实测 216.5 kB/s。跳过 21 个过期发送周期，最长收帧间隔 5.156 ms。保留 fresh 短等待策略，未采用零时长等待。
- CANable 只接收，目标 1000 fps，同组 4 秒测试中，485 每次提交 800 B 的 t800、498 B 的 t492、249 B 的 t249 所测 CAN TX P99 依次为 1.544、0.904、0.455 ms。相应 485 吞吐约 257、245、223 kB/s。短块需按 ACK 放行，台架还要等 FTDI 收齐 800 B 才换向。此实验没有修改全局默认批量大小。
- steady 为 60 秒单向 CAN，XHub 交付 59974 帧，跳过 26 个周期。最长收帧间隔 7.107 ms。duplex 与 duplexlag 为双向短测，后者允许滞后一周期。3 kHz 目标下补发可以提高平均速率，但无法保证等间隔。
- base、phase、pair 为旧调度、固定相位、两帧合并探索。phase 双向 3000 档有 33 个 CANable 回显缺失但 XHub 收到对应帧，另有 XHub 发出序号在对端顺序不一致。pair 双向 3000 且开启 485 时有 1698 帧同时缺回显和 XHub 接收记录。检查未发现板端 CAN RX 丢弃计数增加。缺少独立监听器，无法进一步确认 CANable、USB 和总线各自责任。未采用合并补发。不同实验时段有设备重新枚举或计数重置，不能把跨组变化全部归因于算法。
- low、equal 的 sleep(0) 在本机占用高且出现严重调度延迟。equal 的 3000 档等待 800 B 时，350 ms 内仅收到 580 B，异常结束，已恢复配置。该策略不推荐。没有证据表明必须切换 USB HS 或重写整个 SDK。下一步若追求严格周期，优先在独立监听设备上测硬件时间戳，再评估通用 CAN 定时发送。

## 数据与复测

所有 timing 数组按中位、P99、最大记录微秒。scheduler 是相对当前计划时刻的提交偏差。queue 是提交至 USB 写调用，usb 是调用时长，ack 是从写开始到 SDK 收到板端入队回执，end 是提交至 CANable 接收，gap 为相邻序号到达间隔，jitter 为间隔绝对误差。各段有重叠，不能相加。回执并非物理发送完成，现有固件不能逐帧分离 MCU 排队和线时。时间戳均在主机采集。

压缩 CSV 以 trace 命名，以秒记录同机 perf_counter 采样。peer 后缀为反向。summary.py 汇总日志，verify.py 核查记录，report.py 生成报告。基准组用 bench.py，分块探索用 split.py，单向对照用 rx.py、timed.py，SDK 验证用 paced.py。仅限原隔离台架，按 S18 配置 PYTHONPATH。复测时使用独立目录和新标签，例如 python -B paced.py --isolated validate async fresh repeat1 249 4 1000。
