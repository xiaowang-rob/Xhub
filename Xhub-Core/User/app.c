// ============================================================
// app.c — 应用初始化与协作式主循环
//
// 负责模块上电顺序、Hub 释放、以及把 RS485/CAN 收到的数据接入协议层。
// 具体命令处理在 protocol.c。
// ============================================================
#include "app.h"

#include "board.h"
#include "bsp_usb.h"
#include "can_bus.h"
#include "debug.h"
#include "protocol.h"
#include "rs485.h"

// ---------- 本板配置 ----------
#define APP_RS485_BAUD 115200u
#define APP_CAN_BAUD 500000u
#define APP_READ_CHUNK 64u

void App_Init(void) {
    RS485_Init(APP_RS485_BAUD);
    CAN1_Init(APP_CAN_BAUD);
    Protocol_Init();

    // USB2514B RESET_N：电源稳定后保持低，再释放。
    Delay_Ms(XHUB_HUB_RESET_HOLD_MS);
    Board_Hub_ReleaseReset();
    Delay_Us(XHUB_HUB_STARTUP_US);

    // Hub 就绪后再挂到 Port2。
    if (!bsp_usb_init())
        Board_Led_Set(ENABLE);
}

void App_Process(void) {
    uint8_t buf[APP_READ_CHUNK];
    uint16_t count;
    CanRxMsg msg;

    bsp_usb_task();
    RS485_Task();
    CAN1_Task();

    while ((count = RS485_Read(buf, sizeof(buf))) > 0u)
        Protocol_Feed(PROTO_CH_RS485, buf, count);

    while (CAN1_Receive(&msg))
        Protocol_HandleCan(msg.StdId, msg.Data, (uint8_t)msg.DLC);
}
