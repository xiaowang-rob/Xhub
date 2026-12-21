# V1.0 S2 单板测试

当前板卡为 S2-dev2，USB 0106。构建按 scripts/s1/README.md 从独立的 RC2 源码副本开始，依次应用 s1-usb.patch、s1-crc.patch、s2-diag.patch、rx-pullup.patch，然后编译。省略最后一项为 S2-dev1，USB 0105。

仅限两路均无对端且 Tool 已关闭的台架。按顺序使用 Python 运行 length_s2.py、bench_s2.py 和 mixed_s2.py，均需 --isolated。测试会实际发送 RS485 数据并短暂改变 CAN 模式。0x08 带 LOOP 签名进入单帧静默回环，成功后返回正常模式，原 0x91 上报路径输出合成帧。0x09 读取 RS485 完成、丢弃、接收字节数及 TX 活动、等待 TC、DE 输出状态。

dev1 空载长发后额外收到 00，见 length.log、probe.log。dev2 将 PC11 改为上拉，54 组长度对照与 160 组并发均无额外字节。并发 17580 帧 CAN 静默回环匹配、116800 字节 RS485 完成、6584 次 DAP_Info 成功。仍需外部收发器对测。
