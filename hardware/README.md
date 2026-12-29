# XHub 硬件资料

| 已公开 | 用途 |
| --- | --- |
| [器件索引](datasheets.md) | 查询主要器件型号及参考资料名称 |
| [v1.0 与 v1.2 引脚差异](../docs/hw-v1.2.md) | 对照 RS485 方向控制、CAN 待机、指示灯及 Type-C 信号 |
| [连接与验证](../software/使用说明.md) | 用已组装的板子完成首次通信 |
| [板级定义](../firmware/User/core/board.h) | 核对固件对应的硬件引脚 |

目前没有发布完整 EDA 工程、原理图 PDF、Gerber、贴片坐标和生产 BOM。器件清单和研发笔记仅供核对，不能直接用于制板。v1.1 未作为实板发布。

两版主控均为 CH32V307RCT6。USBHS 运行 CMSIS-DAP，USBFS 运行 CAN 与 RS485 主控通信。v1.2 的 Type-C 功能显示上游声明档位，不能测量实际耗电电流。
