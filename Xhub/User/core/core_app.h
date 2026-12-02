#ifndef XHUB_CORE_APP_H
#define XHUB_CORE_APP_H

// 原 Xhub-Core 主控功能（RS485 / CAN / Hub 管理）在 CH32V307 上的入口。
// 当前阶段只接入外设；USBFS + 协议层在后续阶段加入。

void Core_Init(void);
void Core_Process(void);

#endif
