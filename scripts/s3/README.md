# V1.0 S3-dev1 · 运行时速率

在 S2-dev2 的独立源码副本上应用 rates.patch 后按 S1 的 Release 配置构建。补丁顺序为 s1-usb、s1-crc、s2-diag、rx-pullup、rates。仓库里的 Xhub 目录保留 S0 源码。固件 USB 0107，协议 1。

在仓库根目录用 python scripts/s3/test_rates.py build/s3/Xhub 验证寄存器模拟，s3_pressure.py 接收 RC2 目录和 S3 目录两个参数。两路均无对端时才运行 python scripts/s3/bench_rates.py --isolated，检查配置回读并恢复初始值。实际位时间与传输质量需要用独立设备验证。

USB 命令 0A，空载荷查询，写入为小端 <BIB> 接口、速率、格式。接口 1 为 CAN，格式必须为 0。接口 2 为 RS485，格式 0 至 3 分别为 8N1、8E1、8O1、8N2。回复 8A 的 <BIIB> 为状态、CAN 速率、RS485 速率、串口格式。状态 0 至 3 分别为成功、非法、忙、硬件配置失败。返回值表示固件配置，未测量实际线速。
