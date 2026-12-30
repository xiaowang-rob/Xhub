# Xhub-tool · Python / PySide6 + Fluent-Widgets + pyqtgraph

**Ubuntu 用户**请先完成 [Linux 安装与 USB 权限检查](linux.md)。看到「USB 读写权限正常」后再连接。

Windows 打开 `build/dist/Xhub-tool-v1.2.5.exe`。源码运行使用 Python 3.12，安装 `requirements-build.txt` 后执行 `python gui/app.py`（兼容旧入口 `python sdk/xhub_qt.py`）。单独使用 SDK 只需要 `sdk/requirements.txt`。ROS 2 与 Linux vcan 桥接位于 `ros2/`。当前为 v1.2.5，另支持 v1.0.x 固件，见 [CAN 硬件周期](../scripts/stages/s20/README.md)。

S3-dev1 支持运行时改速。XHub(allow_tx=True) 连接后调用 configure('can', 250000) 或 configure('rs485', 9600, '8E1')，用 recv() 接收 BusConfig 事件，检查 status 为 0。总线数据和回执可能交错到达。configure() 无参数只读，监视模式也能用。配置细节见 [S3](../scripts/stages/s3/README.md)。

## SDK 控制与上位机监测

使用 v1.2.5 工具和配套 SDK。v1.0 硬件用 v1.0.2 固件，v1.2 硬件用 v1.2.3 固件。v1.0 保留 PC12 控制 RS485 方向，监测状态字节 17 为 0xFF，不显示 Type-C 档位。单机同一用户连接一台 XHub，先运行 SDK，再点上位机连接，确认显示“只读监测”。可查看 CAN、RS485 和状态，可记录数据。发送、改速、周期控制和烧录均禁用。SDK 退出后监测断开，手动重连可独立调试。若工具先连接，请先断开再启动 SDK。

Windows 下 SDK 读取 USB FS 的 IN 端点 0x82，经本地单向命名管道提供给一个监测窗口。无监测窗口时不轮询该端点。Linux 直接读取接口 1，已在 Ubuntu 26.04.1 和 v1.0.1 固件上验证。监测数据可能丢失，TX 表示命令入队，不能作为物理发送成功的凭证。周期任务查看状态快照。

## XHub PC 接口

## 如何选择

- 人工调试用 Xhub-tool.exe，适合监测、单次收发和诊断。烧录请阅读随包的使用说明。
- PC 控制或算法优先直接使用 xhub_sdk.py。没有 ROS、中间虚拟设备或额外进程。Linux 和 Windows 共用 USB 传输层。
- ROS 2 新节点可直接用 xhub_ros2.py 发布 CAN 和 RS485，已有依赖 SocketCAN 的驱动可选 xhub_bridge.py。桥接有额外内核、进程调度和队列开销，尚未在 Linux 比较端到端性能。
- 控制端只能有一个。要同时跑多个 SocketCAN 程序，用一个桥接进程和多个 Linux socket。旧固件需独占使用。硬件必须运行支持 0x90、0x91 的固件。PING 成功只说明 USB 控制通道可用。

## SDK

在 sdk 目录使用 Python 3.10+，运行 python -m pip install -r requirements.txt。Windows USBFS 需 WinUSB，Linux 需系统 libusb-1.0 和该 USB 设备访问权限。避免更改 DAPLink 接口。离线验证命令为 python -m unittest test_sdk test_monitor test_xhub_probe 和 python bench_xhub.py。

~~~python
from xhub_sdk import XHub, CanFrame, SerialChunk, Ack

with XHub() as hub:  # 默认只读
    while True:
        e = hub.recv(0.5)
        if isinstance(e, CanFrame):
            print(hex(e.arbitration_id), e.dlc, e.data.hex())
        elif isinstance(e, SerialChunk):
            print(e.data.hex())
        elif isinstance(e, Ack):
            print(e.bus, e.queued)
        else:
            print(hub.health())
~~~

需要写入时，在独立台架用 XHub(allow_tx=True)。例如 hub.send_can(0x321, b'AB', ttl=0.010) 和 hub.write_rs485(b'AB')。ttl 为可选的主机队列有效秒数，只在开始 USB 写入前检查。不要发送后立刻退出上下文，关闭时待发队列会停止。禁止把旧控制命令自动重放。

- CAN 500 kbit/s，支持标准和扩展 ID，数据帧和远程帧均可收发。RS485 为 115200 8N1，1~256 字节发送，接收为字节块，应用协议负责组帧。物理波特率由固件决定。
- send 返回表示本地排队。Ack 表示板端接受或拒绝，尚无总线完成回执或事务 ID。同一通道需要匹配请求时只保持一个未决请求，超时按结果未知处理，禁止盲目重试。
- health() 报告主机解析错误、事件丢弃、接收积压与峰值、发送积压、过期、USB 写完成、板端回执与拒绝数。运行中读数为近似快照。没有设备端序号、硬件时间戳或 CAN 总线确认。控制程序还应按单调时间检查接收数据是否过期。

## 扩展帧与远程帧

硬件 v1.0 请用固件 v1.0.2，硬件 v1.2 请用固件 v1.2.3。仅在隔离测试总线上打开 `XHub(allow_tx=True)`。以下为独立调用示例，每次发送后都应消费回执、检查总线状态。

~~~python
hub.send_can(0x18FF0123, bytes.fromhex("01 02 03 04"), extended=True)
hub.send_can(0x123, b"", extended=True, remote=True, dlc=8)
~~~

默认是 11 位标准数据帧。扩展 ID 即使小于 0x800 也要显式设置 `extended=True`。远程帧数据必须为空，DLC 指请求的长度。接收端同时比较 `arbitration_id`、`extended`、`remote`，避免同号误匹配。`request_can` 与 `can_periodic` 的启动、更新支持相同参数。`send_can_stream` 可传 `extended=True` 批量发送扩展数据帧，也可混合传入含帧类型的 `CanFrame` 对象。ROS 2 使用 `is_extended` 和 `is_rtr`，vcan 使用 EFF 与 RTR 标志。两种桥接默认关闭发送。见[协议与测试边界](../docs/can-classic.md)。

## ROS 2 直连

在已有 ROS 2 环境及 rclpy、can_msgs、std_msgs 的 Python 环境中运行 python3 xhub_ros2.py。接收话题为 /xhub/can/rx (can_msgs/msg/Frame) 和 /xhub/rs485/rx (std_msgs/msg/UInt8MultiArray)。默认不订阅发送。独立台架测试可加 --ros-args -p can_tx:=true -p rs485_tx:=true 订阅对应 /tx。时间戳为 ROS 发布时刻。此例用于集成和监测，未做实时控制验证。

## Linux 兼容桥

仅在需要时使用。创建独立的 vcan，不要指定已有实车设备。需 iproute2、vcan 和 can-utils。

~~~sh
sudo modprobe vcan
sudo ip link add dev vcan_xhub type vcan
sudo ip link set vcan_xhub up
python3 xhub_bridge.py --can vcan_xhub --rs485
# 另一个终端
candump vcan_xhub
~~~

RS485 会打印 /dev/pts/N 路径，单独一个读取程序以 raw 模式使用。默认只把设备数据转给 PC。本地写入虚拟接口不代表物理发送。独立台架可按需启用 --can-tx 或 --rs485-tx。任何能写该 vcan 的程序都能请求发送，务必隔离。桥接使用单个 socket 并禁止接收自身报文。虚拟接口不提供真实总线错误状态、硬件时间戳或物理 ACK。Ctrl+C 退出，按需执行 sudo ip link del vcan_xhub。

## 测试边界

bench.json 是 Windows 主机模拟。对照 25 ms、3 ms 等待读取与独立发送线程，测量请求入队到模拟写回调，连续请求按无响应条件构造。混合负载为 4 万条 8 字节 CAN 和 115200 字节 RS485，预生成后按 64 字节切片输入，约等于 10 秒应用层数据。检查 CAN 顺序及数据和串口逐字节一致。SocketCAN 对照只增加内存打包解包。所有时间均不包含真实 USB、内核 CAN、ROS、线路和对端，不推断实板零丢包。

下一步用独立台架和带序号的对端，比对直连、ROS 直连和 vcan。分别测空闲、双向持续负载、突发、DAP 并发和断线重连。记录序号缺口、重复、乱序、超时、P50/P95/P99/最大往返、主机与设备队列水位、CAN 错误和 485 覆盖。优先解决静默丢失和旧指令重发，再根据尾延迟确定攒包时限及是否需要 HS。

## Windows 构建和验证

从 [Release](https://github.com/xiaowang-rob/Xhub/releases/download/v1.2.5/Xhub-v1.2.5-win64.zip) 解压后直接运行 EXE。源码打包需将压缩包中的 wchisp.exe 放到 software 目录，再用 Python 3.12 安装 requirements-build.txt 并执行 ./package.ps1。输出位于 build/dist。

在 sdk 目录使用 python -B -m unittest 执行离线测试。连接 RC2 实板并断开 GUI 后可用 python -B soak.py 进行约 60 秒的 USB PING 与 DAP_Info 并发测试，不写 CAN 或 RS485。测试结束后重新连接 GUI。

## 实板吞吐复测
rc2-window.jsonl 记录并发压力测试。256 字节、窗口 4 的 2462 次 PING 有 1 次超时，测试停止。rc2-depth2.log 为独立复测，同步运行 DAP_Info。单请求 5542 次与双请求 6151 次无超时或数据不一致，双请求约 157417 有效字节/秒、P99 3.666 ms。推荐有顺序依赖的控制消息单请求，完整性优先时不要将大包无界并发。这些测试只覆盖 USB，不代表 CAN 或 RS485 实测。

## CAN 周期发送

在 S4 及以上队列固件上，按周期生成数据时可用
`hub.send_can_stream(frames, depth=4, batch_size=1, on_event=handle_event)`。
先以 `allow_tx=True` 打开设备。frames 依次产生 (标准帧 ID, 数据字节串)，handle_event 处理接收事件。
batch_size 取 1 到 8，默认 8 保留连续流吞吐。设为 1 时每次取到一帧就提交，不等待下一帧凑批。
depth 单独限制未完成帧数。生成器阻塞时会延后事件处理，Windows 下不保证硬实时。

## CAN 请求与应答

`request_can` 供单线程独占收发使用。设备以 allow_tx=True 打开。每轮使用协议内唯一的序号，同时核对返回 ID 和载荷。以下为 S8 台架协议示例，只适用于配套应答端。

```python
import struct

def exchange(hub, seq, handle_event):
    expected = struct.pack('<II', seq, seq ^ 0x51abcdef)
    return hub.request_can(
        0x321, struct.pack('<II', seq, seq ^ 0xa5a55a5a),
        match=lambda m: (m.arbitration_id == 0x201 and not m.extended
                         and not m.remote and m.data == expected),
        on_event=handle_event, timeout=0.05,
    )
```

调用前须处理完之前的发送确认。接口等待板端接收入队和匹配的 CAN 回复，返回 CanFrame。其他事件由 on_event 处理，回调中不要再次发送或读取。回调应快速返回。超时单位为秒，无法撤回已经发送的帧。发生超时、拒绝、重复应答或回调异常时，当前实例会阻止下一次请求。核实对端状态并重新打开连接，避免重复执行。自由收发可继续使用 send_can、recv 或 send_can_stream。

## S10 高频接收

CAN 汇总表按方向、ID、帧类型计算近 0.5 秒内的平均周期和频率，最多使用 1025 个时间戳。低频时使用最近两个样本。超过 2 秒与最近周期三倍中的较大值未更新时，频率显示为零。逐帧表保留相邻帧的主机时间差。USB 成批交付可能影响瞬时值，不可将其视作总线硬件时间戳。

Python SDK 的 `hub.recv_many(256, timeout=0.02)` 最多等待首个事件 20 ms，随后按队列顺序立即读取，最多返回 256 个已解析事件。无数据时返回空列表，timeout=0 可轮询。包含 CAN、串口、回执和诊断事件。每条连接只使用一个读取者，避免与请求应答或流式发送并发抢读。

## S11 · CAN 调试

- 点击“多 ID 周期”，每行选帧型，填 ID、0 至 8 字节 HEX 数据（远程帧填请求 DLC）和 10 至 60000 ms 周期。最多 8 行。启动会立即发送首轮，停止后保留本次会话中的任务。切换页面、设备拒绝、回执超时和断开连接会停止调度。Windows 下不保证硬实时，错过周期会跳过，已入队的帧无法撤回。
- 筛选框支持 RX 或 TX、十六进制 ID 列表及范围，例 `RX ID:123,200-2FF AA BB`。普通文本匹配 ID、类型、载荷及统计列。
- 负载估算按近 1 秒内的接收帧和发送入队帧计算，使用设备回读的波特率，计入经典 CAN 位填充和帧间隔。重发和错误帧不在统计内，发送入队不能保证对端收到。
- “导出 CSV”保存当前视图。“持续记录”创建新文件，后台写入全部 CAN 收发明细，不受暂停显示、清空和筛选影响。按“停止记录”或断开会结束记录。请留足磁盘空间，写入队列满或磁盘错误时中断并提示。TX 时间为板端入队回执的主机时间。

## S14-dev1 · V1.0 高速 RS485

USB 010b 可选 3000000、3600000、4000000、4235294 和 4500000。建议两端从 4000000、8N1 开始。4500000 是该时钟配置的最高档，需对端和线缆匹配。设备上电仍默认 115200，请在 RS485 页选择后点击应用配置。固件文件为 XHub-V1.0-S14-dev1.bin。实测条件与限制见 scripts/s14/README.md。

## S17-dev1 · V1.0 并发收发

USB 010c。沿用 S14 的波特率，新增 SDK rs485_diagnostics()。用 recv() 读取 Rs485Diagnostics。保留原有透传模式和 S14 固件。[台架记录](../scripts/stages/s17/README.md)

## S18 · Python SDK

S17-dev1 板卡支持可选异步连接。默认同步方式和 GUI 保持不变。在 sdk 目录使用 python -m pip install -r requirements-async.txt 安装可选依赖。参见 [接口及性能对照](../scripts/stages/s18/README.md)。

## S19 · CAN 周期调度

Python SDK 的 xhub_timing.CanPacer 使用固定时间表，默认跳过已错过的周期。它不自行发帧，不撤销已经提交的数据。详见 [测试结果与用法](../scripts/stages/s19/README.md)。

## S20-dev1 · V1.0 硬件周期发送

USB 010d。连接并设置波特率后，在 CAN 页点击“硬件周期”。支持一个标准数据帧，新固件也支持扩展帧和远程帧，200～60000 µs，最低周期还受波特率限制。发送时可应用更新或停止。主机每 100 ms 续期，500 ms 未续期自动停止。已上总线的数据无法撤回。多 ID 仍由主机调度。[使用和实测](../scripts/stages/s20/README.md)
