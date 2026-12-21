from pathlib import Path
import json,gzip,csv
def rows(name):
 return [json.loads(l) for l in Path(name+'.log').read_text(encoding='utf-8-sig').splitlines() if l.startswith('{')]
def count(name):
 with gzip.open(name+'.csv.gz','rt') as f:return sum(1 for _ in f)
lines=['''# S20-dev1 · 单 ID 硬件周期发送

XHub V1.0，CH32V307RCT6，USB 010d。基于 S17 的源码应用 [补丁](s20.patch)，固件已烧录并通过 ISP 校验，镜像 [XHub-V1.0-S20-dev1.bin](../../README.md#快速开始) SHA256 为 5236113498F5E2BE87066BCB2E708DFC658915A43192B8ECD2B1BA38BC8876B8。Flash 62452 B，RAM 56212 B。保留 S17 镜像和 Xhub-tool-pre-S20.exe。65 项 SDK 测试、Qt 模拟操作、打包 EXE 的 --self-test 已通过，Qt 源码实机操作见 [live.log](live.log)。

## 使用

连接后应用 CAN 波特率，打开 CAN 页的“硬件周期”。输入十六进制标准 ID、0～8 字节数据和周期，点击启动。可修改参数后点击应用更新，点击停止或关闭对话框结束。旧版固件禁用此入口。多 ID 软件周期与原有透传均保留。单任务，不支持扩展帧、远程帧或 CAN FD。

- 硬件 TIM3 以 1 MHz 计数，周期范围 200～60000 µs，同时要求不小于 150 位的总线时间。1 Mbps 下 1000 µs 对应 1 kHz，333 µs 约为 3003 Hz，200 µs 对应 5 kHz。频率输入按整数微秒量化。
- 周期任务运行时保留邮箱 2，普通 CAN 仍可使用另外两个邮箱。任务只能在空闲时启动。邮箱忙时跳过并请求取消上一次尚未完成的帧，不在软件队列中补发。更新不改变周期时保留定时器相位，已进入总线的帧无法撤回。
- 上电关闭，主机每 100 ms 续期。500 ms 未续期、USB 未就绪或检测到 Bus-Off 时停发。掉线测试是软件关闭连接，未实测拔线和 Bus-Off。不要把此超时用作执行器安全保护。停止后应检查 active、pending 和完成数。
- 频率与抖动取自 CANable 在 Windows 的 USB 回调时间，包含仲裁、适配器缓存及主机调度。非总线硬件时间戳。skipped 只统计定时中断观察到邮箱忙的次数，不计多个中断合并。周期帧载荷固定，按内容及数量核对，无法区分等量重复和漏帧。

## Python SDK

XHub(allow_tx=True) 的 can_periodic(op, token, ...) 只负责提交。使用 recv() 读取 CanPeriodic，并将其他事件交给原有总线处理。每次启动使用新的非零 uint32 会话标记，避免旧续期误作用于后续任务。只允许一个 USB 控制端。保持单个未完成控制请求，超时停止续期并查询状态，不自动重试启动。

|op|含义|附加参数|
|---|---|---|
|0|查询|token 为 0，默认值|
|1|启动|arbitration_id、data、period_us|
|2|更新|完整替换 ID、数据和周期|
|3|续期|仅传会话标记|
|4|停止|仅传会话标记|

协议命令 0x0E，操作码 u8，非查询时追加 token u32，启动和更新再追加周期 u16、ID u16、DLC u8 及数据。回复 0x8E，长度 24 字节，小端 BBH5I，依次为 op、status、周期、token、提交数、完成数、跳过数、flags。status 0 成功、1 参数错误、2 忙、3 会话失效。flags 位 0 为运行中，位 1 为仍在途，高字节 1 超时、2 Bus-Off、3 USB 未就绪。

## 1 Mbps 单向台架

|周期 µs|测试秒数|实测 Hz|完成/实收|跳过|间隔绝对误差 P99 µs|最大间隔 µs|
|---:|---:|---:|---:|---:|---:|---:|''']
for n in ['smoke','scan','long']:
 for r in rows(n):
    assert count(r['name'])-1==r['received']==r['completed']==r['submitted']
    if n=='smoke':continue
    lines.append(f"|{r['period']}|{r['seconds']}|{r['hz']}|{r['completed']}/{r['received']}|{r['skipped']}|{r['jitter99']}|{r['gap_us'][-1]}|")
for n in ('fast','long'):
 r,=rows('mixed'+n)
 assert r['ok'] and count('hw'+n)==r['tx']['got']==r['done']
lines.append('''
## 并发和异常验证

- [双路并发](mixedlong.log) 在约 60.027 秒内定时发送 60024 帧，对端收到 60024 帧，平均 999.9675 Hz。反向 59996 帧全部匹配，回显齐全。4 Mbps RS485 交替 800 B，累计 15985600 B，266.3 kB/s，未新增 DMA 覆盖。测试进程约占单核 38.2%，不含 CANable 子进程。停止前等待最后一组 485 收发结束，因此时长略多于 60 秒。
- 并发时 CANable 观察到的间隔绝对误差 P99 为 85 µs，[S19 PC 调度](../s19/final.log) 为 520.4 µs。485 分块与 PC 收发循环不同，该对比反映整套方案。单向长测最大回调间隔 18.816 ms，并发长测为 3.418 ms，仍需独立硬件时间戳核验。
- [启动、更新、超时](smoke.log) 含错误会话、重复启动和忙时更改波特率的拒绝检查。主机停止续期后约 499.38 ms 停止。[普通帧共存及关闭连接](disconnect.log) 普通帧 100/100、周期帧 517/517，最后一帧距末次续期提交 499.27 ms。[上位机](live.log) 更新前后共收到 1409 帧，停止状态回读通过。
- 已恢复 500 kbit/s、115200 8N1，硬件任务关闭。尚未测试长时间 5 kHz、实物拔线、拥塞故障、DAP 并发。

## 复测

仅用于已确认的隔离台架。Windows、SDK 与 S18 依赖，PYTHONPATH 含 Xhub-tool/sdk 和 scripts/s14。使用独立目录保存数据。python -B verify.py --isolated smoke smoke 可更换最后两个参数为 scan scan 或 long long。并发用 python -B mixed.py --isolated long async 1 800，需要相邻 scripts/s16/peer16.py。live.py 和 disconnect.py 也要求 --isolated。report.py 读取日志和压缩 CSV 复核计数。
''')
Path('README.md').write_bytes(('\n'.join(lines)+'\n').encode())
