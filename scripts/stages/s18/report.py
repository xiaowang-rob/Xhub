from summary import results,Path
lines=['''# S18 · Windows Python SDK 双总线对照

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
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|''']
for name in ['baseline','async','wait','batch','both','api','syncapi','stress','long','sync60']:
 p=Path(name+'.log')
 assert 'restored' in p.read_text(encoding='utf-8-sig')
 rows=list(results(p))
 assert rows
 for r in rows:
    a,b,t=r['rx'],r['tx'],r['sec']
    h=r['health']
    assert a['exact'] and b['exact'] and b['sent']==r['done']
    assert not any(h[k] for k in ['crc_or_length_errors','host_drops','tx_rejected','tx_expired'])
    lines.append(f"|[{name}]({p})|{t}|{r['backend']}|{r['wait']}|{r['limit']}|{r['fps']}|{a['got']/t:.1f}/{b['sent']/t:.1f}|{a['p99']}/{b['p99']}|{r['totalBps']/1000:.1f}|{r['cpuCorePct']}|{a['sent']-r['echoes']}|{r['ok']}|")
lines.append('''
## 结果边界

全部通过包含 CANable 发送回显完整性。异步 api 的 2500 档与 long 各有一条回显缺失，接收端数据均齐全。3000 档的 XHub 实发低于目标。DMA 中已有的覆盖计数来自 S17 人工暂停读取，按增量核对。后续应独立测量发送调度抖动和回显缺失，避免直接据此判定 USB FS 带宽不足。

## 复测

设置 PYTHONPATH 包含 Xhub-tool/sdk 和 scripts/s14，原隔离台架及 S16 依赖。前五组为 bench.py 与 async18.py 实验版，后续使用 testbench.py 直接调用正式 SDK。运行 python -B testbench.py --isolated long async 1 800，替换 async 为 sync 即为同条件对照。long 可替换为 compare 或 stress。reopen.py --isolated 检查同步异步交替开关连接，未执行物理拔插。summary.py 和 report.py 离线读取日志。''')
Path('README.md').write_bytes(('\n'.join(lines)+'\n').encode())
