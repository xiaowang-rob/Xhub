# S12 · RS485 双节点实测

XHub V1.0、S5-dev1（USB 010a）与 CH340 COM7，Windows 驱动 3.9.2024.9。仅在这两个设备的 A/B 隔离连线上复测。关闭其他端口使用者，确认 COM7 和 XHub 均为 115200、8N1，使用工程 Python 环境执行 `python -B rs485.py --isolated`。脚本会发随机二进制数据并临时更改数据格式，结束时核对恢复值。COM7 实例路径、XHub 序列号和 USB 口均需匹配。使用 pyusb、libusb-package 和仓库内 SDK。

## 完整复测 repeat.log

| 项目 | 结果 |
|---|---|
| 4 KiB 双向逐字节核对 | COM7 → XHub 11515 B/s，XHub → COM7 11471 B/s |
| 32 KiB 双向逐字节核对 | COM7 → XHub 11527 B/s，XHub → COM7 11501 B/s |
| 1 至 256 字节立即应答 | 200 轮无差异，扣除标称线时后中位 3.310 ms，P99 4.088 ms |
| Modbus RTU 读保持寄存器 | 50 轮，最长接收 255 字节 |
| Modbus ASCII 读保持寄存器 | 50 轮，最长接收 511 字节 |
| 错误校验与下一帧恢复 | RTU、ASCII 各 10 组均识别错误并恢复 |
| 8E1、8O1、8N2 | 各 12 轮双向 128 字节通过 |

115200、8N1 标称有效速率为 11520 B/s。计时包含主机和 USB，略超标称值不能解释为突破物理线速。应答附加耗时包含两端主机调度、USB 和软件处理，不能直接作为收发器方向切换时间。XHub 发送长流时按最多 256 字节拆包。用 COM7 模拟从站，坏帧测试按一对坏帧和好帧送入工具解码器。记录中的串口格式均经回读和双向数据比对，未用示波器核查位宽。stream.log 和 protocol.log 为首轮独立测试。

## 当前限制

config_check.py --isolated 按 [Windows 串口接口](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntddser/ni-ntddser-ioctl_serial_set_baud_rate) 分别读回并原样写入波特率和数据格式。config.log 显示原样写入 115200 也报 WinError 31，数据格式写回正常。因此本轮仅沿用 COM7 已有波特率，无驱动或固件变更。其他速率仍需可正常改速的 485 对端复核。
