# XHub-Core V1.2 首板适配

V1.0 S20-dev1 维护标签为 `hw-v1.0-s20-dev1`。跳过 V1.1。依据用户提供的 SCH_Schematic1_1_2026-12-23.pdf 第 1、3、4、5 页，板子字段为 Xhub-Core V1.2，图框版本仍为 V1.1。PDF SHA256 为 `bff437299ec407401ef03c7ff448bdcea93b7ccdb2c12a84c452d923abf8c3b2`。

|功能|V1.0|V1.2|
|---|---|---|
|RS485 DE 与 /RE|PC12|PA15，默认低电平接收|
|CAN STB|无 MCU 控制|PA0，上电保持高，CAN1 初始化成功后拉低|
|DAP 连接、活动灯|PB3、PB4|PA9、PA8，低有效|
|状态灯|PD2|PA10，低有效|
|TUSB320LA OUT1、OUT2|无|PD2、PC12，外部上拉，仅输入，暂不按电流档位调整供电|

保留 8 MHz 晶振、USBHS DAP、USBFS 主控、PC0 Hub 复位、PB8/9 CAN、PC10/11 USART3、PA1/2/3 目标 SWD。PA4/PA5 沿用 U5 外供控制和故障锁存。无故障时自动开启外供，首次上电请断开外接负载。

## 离线构建

```powershell
python scripts/baseline.py --hw 1.0
python scripts/isp.py check --hw 1.0
python scripts/baseline.py --hw 1.2
python scripts/isp.py check --hw 1.2
```

V1.0 默认输出到 build/verified，V1.2 输出到 build/v1.2/verified。直接使用 CMake 时分别指定 -DXHUB_HW=1.0 或 -DXHUB_HW=1.2，并使用独立构建目录。仅使用带板号的镜像。两板 MCU 相同，BOOT UID 无法推断硬件版本。严禁混刷，V1.0 固件会驱动新板电流检测线。

## 待实测

1. 空载核对电源、PA4/5、PC12 和 PD2，确认双 USB 枚举和主控版本 0120。
2. 检查三颗 LED、SWD、PA0 待机切换，隔离双节点验证 CAN 收发与硬件定时。
3. 检查 PA15 方向切换和末字节，使用支持 4 Mbps 的对端验证双向 RS485，再做 CAN 并发。
