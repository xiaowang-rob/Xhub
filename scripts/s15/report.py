from summary import rows,summary,Path
import csv
scan=rows('scan')
fault=rows('fault')
long=rows('long')
assert (len(scan),len(fault),len(long))==(14,3,1)
with open('capacity.csv','w',encoding='utf-8-sig',newline='') as f:
    out=csv.writer(f)
    out.writerow('ids event delay_us per_id_hz round_p50_ms round_p99_ms round_max_ms over_1ms rounds late_percent'.split())
    for r in scan+fault+long:out.writerow(summary(r))
r=long[0]
assert r['ids']==6 and r['seconds']>=60
lines=['''# S15 · GO-M8010-6 多地址模拟轮询

**结论**　现有 Windows Python 逐台请求应答路径没有验证出满足每轮 1 ms 截止时间的配置。两台加速组平均每台超过 1 kHz，但整轮超期 9.36%。六台目标留待后续特殊模式验证。测试没有使用真实电机。

## 测试条件与计时

- XHub V1.0，S14-dev1，4 Mbps、8N1。单台 Windows 电脑同时运行控制端与一个 FTDI 模拟端。两个 USB 接口及 A/B 差分线均参与传输，多个地址共享同一台模拟器。运行时不接电机或其他 485 主机。
- 按 [GO 手册第 8 章](https://zju-helloworld.github.io/Wiki/组件说明/机器人通用组件/设备应用/电机设备.assets/GO-M8010-6电机使用手册v1.2.pdf) 组织 17 字节模式 0 请求与 16 字节模拟反馈，ID 从 0 顺序递增。校验采用 CRC-CCITT 反射形式、初值 0。用模拟位置字段检查轮次新鲜度，真实电机不会提供这样的轮次回显。模拟双方共用编码逻辑，尚未与原厂电机互操作验证。
- 普通组使用 FTDI 1 ms 接收定时。触发组在模式 0 下选取测试位置值，使 CRC 末字节为 0x42，利用 FTDI 事件字符提前交付，属于特定报文的台架优化。真实动态命令不能依赖固定 CRC 尾字节。两组都含 Windows 调度及模拟端软件开销，不能据此断定真实电机上限。
- 按 ID 依次下发，每次收齐并校验再发下一个。整轮耗时从第一条请求提交前到最后一条反馈验证完毕。每台有效频率按成功轮数除实测时长计算。每轮超过 1 ms 计为超期，和无回复超时分开。每个 ID 的更新间隔另存于原始数据。P99 取最近秩。
- 对比 [S14](../s14/verify.log) 的 8+8 字节触发测试为 2741 轮/秒，S15 换成 17+16 字节后需重新测量。每个地址纯线时 82.5 µs，6 台占 495 µs，余下 505 µs 需覆盖所有换向、响应和调度。

## 每档约 3 秒的快速筛查

| 地址数 | 普通每台 Hz | 触发每台 Hz | 触发整轮 P50 ms | P99 ms | 最大 ms | 触发超期占比 |
|---:|---:|---:|---:|---:|---:|---:|''']
for a,b in zip(scan[:7],scan[7:]):
    assert a['ids']==b['ids'] and not a['event'] and b['event']
    k,_,_,hz,p50,p99,worst,late,n,pct=summary(b)
    lines.append(f"| {k} | {a['per_id_hz']} | {hz} | {p50} | {p99} | {worst} | {pct}% |")
k,_,_,hz,p50,p99,worst,late,n,pct=summary(r)
lines.append(f"""
## 六地址长测与异常恢复

60 秒触发组完成 {n:,} 轮，共 {r['valid']:,} 次有效反馈，每台 {hz} Hz。整轮中位数 {p50} ms，P99 为 {p99} ms，最长 {worst} ms，超期 {late:,} 轮。没有丢失模拟反馈。只有六地址组做了 60 秒复测，其他组属于短测。

模拟端每次额外等待 25、50、100 µs 时，六地址每台分别为 {fault[0]['per_id_hz']}、{fault[1]['per_id_hz']}、{fault[2]['per_id_hz']} Hz。错 ID、损坏 CRC、3 ms 内无应答各注入 20 次，均被台架脚本识别，随后各 20 次合法请求恢复。尚未覆盖迟到回复、真实断线重连或执行器故障保护。

## RS485 SDK 可选特殊模式（暂缓）

默认保留通用透传。后续特殊模式拟采用 MCU 定时轮询。PC 每轮批量下发目标与有效期，MCU 用发送完成中断释放方向，确认反馈后再换 ID，记录本地时间戳和过期状态。超期不复用旧反馈，不自动重发运动命令。先用独立低延迟模拟从站或逻辑分析仪分离对端延迟，再按 1、2、3、4、6、8 台逐档验证。六台 1 kHz 的平均每台总预算为 166.67 µs，扣除线时余约 84.17 µs。

## 文件与复测

[统计表](capacity.csv) · [短测](scan.log) · [异常注入](fault.log) · [长测](long.log) · [容量规划](../../docs/GO-M8010-6-RS485.md)

在本目录使用 Windows Python、FTDI D2XX、pyusb、libusb-package 和项目 SDK。仅限原隔离台架，XHub 初始 115200、8N1，使用 python -B poll.py --isolated smoke 检查连接，随后分别用 scan、fault、long 代替 smoke。每次在独立输出目录执行可保留历史结果。将标准输出保存为对应名称的 .log 文件，运行 summary.py 复核。压缩 CSV 命名包含测试组、地址数、事件字符开关和附加延迟。第一列为整轮耗时，其余为各地址的更新间隔，单位 µs。""")
Path('README.md').write_bytes(('\n'.join(lines)+'\n').encode())
