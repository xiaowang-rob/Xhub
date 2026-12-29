# S18 · Windows Python SDK 双总线对照

V1.0，S17-dev1（010c），USB FS，CANable 和 FTDI <XHUB_FTDI_SERIAL>，固件与 GUI 均未改动。选择同步模式可减少本台架的 CPU 开销。需要提高 485 吞吐和降低 CAN 接收延迟时，可选异步模式。未验证 Linux、ROS 2、多板同时连接、物理拔线恢复或硬实时性能。

## 接口

在 Xhub-tool/sdk 中使用 python -m pip install -r requirements-async.txt 安装可选依赖。默认 XHub() 延续同步 PyUSB 路径。异步使用 libusb1 3.4.0，预提交 8 个 64 字节 IN 读取，按提交顺序重组，OUT 保持单笔在途。只接受一台符合描述符检查的 S17 设备。失败后不自动重发或切换模式。

```python
from xhub_sdk import XHub
with XHub(transport="async") as hub:
    hub.rs485_diagnostics()
    print(hub.recv_many(timeout=0.1))
```

启用 allow_tx=True 后，两种模式均支持 write_rs485_batch(data, ttl=...)。每次提交 1～996 字节，每 249 字节封装一个命令，共用一次 USB 写入。返回值是应收到的 ACK 数，调用方需按序检查全部 rs485 ACK，并继续处理穿插的 CAN 与 485 事件。单个 ACK 只表示固件是否接纳该分块。部分接纳、超时或断线时不自动重试。TTL 只控制主机队列等待时间。不同批次的发送节奏和换向由调用方管理，不保证连续无间隔。通用透传不包含电机轮询。

## 台架

沿用 [S17](../s17/README.md)。CAN 1 Mbps，8 字节标准帧。485 为 4 Mbps、8N1，每次 800 字节交替收发，等待 FTDI 实收后再发。747 表示分两次 USB 提交 747 和 53 字节，800 表示一次提交。等待 1 表示 XHub 发送期间使用 recv_many(timeout=0.00012) 等待事件，等待 0 表示忙轮询。实际等待精度取决于 Windows。另一方向均为 150 µs。CPU 是测试进程相对单核占用，包含 FTDI 与 Python 调度，不含 CANable 子进程。CPU 下降包含测试循环改变的收益，不能全部归因于 SDK。P99 以 XHub 为参照，计同机发送进程提交到接收进程取得报文的延迟。

|组别|秒|USB|等待|批量 B|每方向目标|CAN 实收/实发 fps|RX/TX P99 ms|485 kB/s|CPU %|少回显|全部通过|
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
|[baseline](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/baseline.log)|3|sync|0|747|1000|999.7/995.3|2.312/1.751|208.8|93.1|0|True|
|[baseline](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/baseline.log)|3|sync|0|747|2500|2476.0/2329.0|2.245/2.101|200.8|92.7|0|True|
|[async](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/async.log)|3|async|0|747|1000|991.0/990.3|1.104/2.328|251.6|93.7|0|True|
|[async](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/async.log)|3|async|0|747|2500|2497.7/2194.0|2.45/3.97|211.3|119.2|0|True|
|[wait](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/wait.log)|3|sync|1|747|1000|1000.0/998.7|1.74/1.556|214.6|42.2|0|True|
|[wait](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/wait.log)|3|sync|1|747|2500|2475.0/2315.7|1.91/1.685|205.6|67.4|0|True|
|[batch](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/batch.log)|3|sync|1|800|1000|1000.0/999.7|1.941/1.737|221.4|31.2|0|True|
|[batch](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/batch.log)|3|sync|1|800|2500|2481.3/2308.0|2.508/1.764|229.5|60.4|0|True|
|[both](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/both.log)|3|async|1|800|1000|1000.0/999.0|0.631/1.52|264.6|55.3|0|True|
|[both](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/both.log)|3|async|1|800|2500|2500.0/2318.3|0.701/1.845|266.8|71.3|0|True|
|[api](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/api.log)|3|async|1|800|1000|996.3/991.0|0.792/1.704|261.4|57.8|0|True|
|[api](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/api.log)|3|async|1|800|2500|2497.7/2304.7|0.828/1.906|265.7|82.2|1|False|
|[syncapi](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/syncapi.log)|3|sync|1|800|1000|1000.0/999.0|1.77/1.661|220.9|39.0|0|True|
|[syncapi](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/syncapi.log)|3|sync|1|800|2500|2499.3/2338.0|1.948/1.754|231.1|56.2|0|True|
|[stress](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/stress.log)|4|async|1|800|1500|1489.5/1436.0|0.846/1.874|262.8|64.2|0|True|
|[stress](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/stress.log)|4|async|1|800|2000|1987.0/1909.0|0.704/1.83|263.4|61.3|0|True|
|[stress](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/stress.log)|4|async|1|800|2500|2499.8/2321.2|0.882/1.899|263.9|68.3|0|True|
|[stress](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/stress.log)|4|async|1|800|3000|2980.2/2637.0|0.856/2.002|263.4|83.9|0|True|
|[long](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/long.log)|60|async|1|800|1000|999.5/995.1|0.736/1.709|266.0|57.5|1|False|
|[sync60](https://github.com/xiaowang-rob/Xhub/blob/b96cc00ebff1a1e719954863c317aa221dc85f18/scripts/stages/s18/sync60.log)|60|sync|1|800|1000|999.8/998.9|1.911/1.721|223.6|47.9|0|True|

## 结果边界

全部通过包含 CANable 发送回显完整性。异步 api 的 2500 档与 long 各有一条回显缺失，接收端数据均齐全。3000 档的 XHub 实发低于目标。DMA 中已有的覆盖计数来自 S17 人工暂停读取，按增量核对。后续应独立测量发送调度抖动和回显缺失，避免直接据此判定 USB FS 带宽不足。

## 复测

设置 PYTHONPATH 包含 Xhub-tool/sdk 和 scripts/s14，原隔离台架及 S16 依赖。前五组为 bench.py 与 async18.py 实验版，后续使用 testbench.py 直接调用正式 SDK。运行 python -B testbench.py --isolated long async 1 800，替换 async 为 sync 即为同条件对照。long 可替换为 compare 或 stress。reopen.py --isolated 检查同步异步交替开关连接，未执行物理拔插。summary.py 和 report.py 离线读取日志。
