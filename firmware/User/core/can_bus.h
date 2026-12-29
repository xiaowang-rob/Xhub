#ifndef XHUB_CAN_BUS_H
#define XHUB_CAN_BUS_H

#include <stdbool.h>
#include <stdint.h>
void CAN1_PeriodicPoll(bool online);
void CAN1_MonitorSnapshot(uint8_t out[24]);
void CAN1_Periodic(const uint8_t *, uint16_t, uint8_t [24]);

#include "ch32v30x.h"
#include "ch32v30x_can.h"

// CAN1 驱动（PB8/PB9，经典 CAN 2.0B）
//
// 接收走 RX0 中断 + 环形队列；发送走 mailbox，非阻塞。
// 错误状态在 SCE 中断里更新，Bus-Off 由 ABOM 自动恢复。

typedef struct {
    uint32_t rx_frames;
    uint32_t rx_dropped;
    uint32_t tx_frames;
    uint32_t tx_failed;
    uint32_t bus_off;
    uint8_t  tec;
    uint8_t  rec;
    bool     error_passive;
} tCanStats;

uint32_t CAN1_Baud(void);
uint8_t CAN1_SetBaud(uint32_t rate);
// Counters include both hardware and software pending frames.
typedef struct {
    uint32_t accepted, completed, rejected, failed, rx_dropped;
    uint8_t pending, capacity, peak, mailboxes;
} CanQueueStats;
typedef struct {
    uint32_t buffered, dropped, hw_overruns;
    uint16_t depth, capacity, peak, reserved;
} CanRxStats;
void CAN1_RxStats(CanRxStats *out);
void CAN1_QueueStats(CanQueueStats *out);
bool CAN1_Init(uint32_t baudrate);
// Bench only. On success the ordinary RX path forwards one synthetic frame.
uint8_t CAN1_TestSilent(uint16_t id, const uint8_t *data, uint8_t len);

// 非阻塞发送；返回 false 表示参数非法或发送队列满。
bool CAN1_SendWire(const uint8_t *payload, uint16_t len);
bool CAN1_Send(uint32_t id, bool extended, const uint8_t *data, uint8_t len);

// 从接收队列取一帧；返回 false 表示队列为空。
bool CAN1_Receive(CanRxMsg *message);

// 配置标准帧 ID/掩码过滤器（FIFO0）。id/mask 为 11 位标准 ID。
bool CAN1_SetFilter(uint32_t id, uint32_t mask);

// 主循环调用：目前只做队列维护，保留给后续协议层。
void CAN1_Task(void);

// 中断入口（由 ch32f20x_it.c 调用）。
void CAN1_RxIrqHandler(void);
void CAN1_TxIrqHandler(void);
void CAN1_SceIrqHandler(void);

const tCanStats *CAN1_Stats(void);

#endif
