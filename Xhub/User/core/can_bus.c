// ============================================================
// can_bus.c — CAN1 驱动（PB8/PB9，经典 CAN 2.0B）
//
// 接收：RX0 中断 -> 环形队列 -> CAN1_Receive()。
// 发送：mailbox，非阻塞。
// 错误：SCE 中断更新 TEC/REC 与 Bus-Off 计数。
// ============================================================
#include "can_bus.h"

#include <stddef.h>

// ---------- 本板配置 ----------
#define CAN1_PCLK_HZ 72000000u
#define CAN1_BIT_TQ 18u
#define CAN_RX_QUEUE_SIZE 32u

_Static_assert((CAN_RX_QUEUE_SIZE & (CAN_RX_QUEUE_SIZE - 1u)) == 0u,
               "CAN RX queue size must be a power of two");

// ---------- 实例 ----------
static struct {
    CanRxMsg queue[CAN_RX_QUEUE_SIZE];
    volatile uint16_t head;
    volatile uint16_t tail;
    tCanStats stats;
} can1;

// ---------- 内部函数 ----------
static void can1_apply_filter(uint32_t id, uint32_t mask) {
    CAN_FilterInitTypeDef filter = {0};

    filter.CAN_FilterNumber = 0;
    filter.CAN_FilterMode = CAN_FilterMode_IdMask;
    filter.CAN_FilterScale = CAN_FilterScale_32bit;
    // 标准帧 ID 位于 32 位过滤器的 bit[31:21]
    filter.CAN_FilterIdHigh = (uint16_t)((id & 0x7FFu) << 5);
    filter.CAN_FilterIdLow = 0;
    filter.CAN_FilterMaskIdHigh = (uint16_t)((mask & 0x7FFu) << 5);
    filter.CAN_FilterMaskIdLow = 0;
    filter.CAN_FilterFIFOAssignment = CAN_Filter_FIFO0;
    filter.CAN_FilterActivation = ENABLE;
    CAN_FilterInit(&filter);
}

static void can1_update_errors(void) {
    uint32_t errsr = CAN1->ERRSR; // CH32: TEC[23:16], REC[31:24]

    can1.stats.tec = (uint8_t)((errsr & CAN_ERRSR_TEC) >> 16);
    can1.stats.rec = (uint8_t)((errsr & CAN_ERRSR_REC) >> 24);
    can1.stats.error_passive = (errsr & CAN_ERRSR_EPVF) != 0u;
    if (errsr & CAN_ERRSR_BOFF) {
        can1.stats.bus_off++;
    }
}

// ---------- 对外接口 ----------
bool CAN1_Init(uint32_t baudrate) {
    CAN_InitTypeDef can = {0};
    NVIC_InitTypeDef nvic = {0};
    uint32_t divisor;

    if (baudrate == 0u || baudrate > (CAN1_PCLK_HZ / CAN1_BIT_TQ))
        return false;
    if ((CAN1_PCLK_HZ % (baudrate * CAN1_BIT_TQ)) != 0u)
        return false;

    divisor = CAN1_PCLK_HZ / (baudrate * CAN1_BIT_TQ);
    if (divisor == 0u || divisor > 1024u)
        return false;

    RCC_APB1PeriphClockCmd(RCC_APB1Periph_CAN1, ENABLE);
    CAN_DeInit(CAN1);

    can.CAN_Prescaler = (uint16_t)divisor;
    can.CAN_Mode = CAN_Mode_Normal;
    can.CAN_SJW = CAN_SJW_1tq;
    can.CAN_BS1 = CAN_BS1_15tq;
    can.CAN_BS2 = CAN_BS2_2tq;
    can.CAN_TTCM = DISABLE;
    can.CAN_ABOM = ENABLE; // Bus-Off 自动恢复
    can.CAN_AWUM = DISABLE;
    can.CAN_NART = DISABLE;
    can.CAN_RFLM = DISABLE;
    can.CAN_TXFP = DISABLE;

    if (CAN_Init(CAN1, &can) != CAN_InitStatus_Success)
        return false;

    can1.head = 0u;
    can1.tail = 0u;
    can1.stats.rx_frames = 0u;
    can1.stats.rx_dropped = 0u;
    can1.stats.tx_frames = 0u;
    can1.stats.tx_failed = 0u;
    can1.stats.bus_off = 0u;
    can1.stats.tec = 0u;
    can1.stats.rec = 0u;
    can1.stats.error_passive = false;

    can1_apply_filter(0u, 0u); // 默认放行全部

    CAN_ITConfig(CAN1, CAN_IT_FMP0 | CAN_IT_ERR, ENABLE);

    nvic.NVIC_IRQChannel = USB_LP_CAN1_RX0_IRQn;
    nvic.NVIC_IRQChannelPreemptionPriority = 2;
    nvic.NVIC_IRQChannelSubPriority = 0;
    nvic.NVIC_IRQChannelCmd = ENABLE;
    NVIC_Init(&nvic);

    nvic.NVIC_IRQChannel = CAN1_SCE_IRQn;
    nvic.NVIC_IRQChannelPreemptionPriority = 3;
    NVIC_Init(&nvic);

    return true;
}

bool CAN1_Send(uint32_t id, bool extended, const uint8_t *data, uint8_t len) {
    CanTxMsg msg = {0};

    if (data == NULL || len > 8u)
        return false;

    if (extended) {
        if (id > 0x1FFFFFFFu)
            return false;
        msg.ExtId = id;
        msg.IDE = CAN_Id_Extended;
    } else {
        if (id > 0x7FFu)
            return false;
        msg.StdId = (uint16_t)id;
        msg.IDE = CAN_Id_Standard;
    }
    msg.RTR = CAN_RTR_Data;
    msg.DLC = len;
    for (uint8_t i = 0u; i < len; ++i)
        msg.Data[i] = data[i];

    if (CAN_Transmit(CAN1, &msg) == CAN_TxStatus_NoMailBox) {
        can1.stats.tx_failed++;
        return false;
    }
    can1.stats.tx_frames++;
    return true;
}

bool CAN1_Receive(CanRxMsg *message) {
    if (message == NULL || can1.head == can1.tail)
        return false;

    *message = can1.queue[can1.tail];
    can1.tail = (uint16_t)((can1.tail + 1u) & (CAN_RX_QUEUE_SIZE - 1u));
    return true;
}

bool CAN1_SetFilter(uint32_t id, uint32_t mask) {
    if ((id & ~0x7FFu) != 0u || (mask & ~0x7FFu) != 0u)
        return false;
    can1_apply_filter(id, mask);
    return true;
}

void CAN1_Task(void) {
    // 队列由中断维护，这里保留给后续协议层/超时处理。
}

void CAN1_RxIrqHandler(void) {
    if (CAN_GetITStatus(CAN1, CAN_IT_FMP0) == RESET)
        return;

    // 一次中断可能堆积多帧，取空 FIFO0。
    while (CAN_MessagePending(CAN1, CAN_FIFO0) > 0u) {
        CanRxMsg msg;
        CAN_Receive(CAN1, CAN_FIFO0, &msg);

        uint16_t next = (uint16_t)((can1.head + 1u) & (CAN_RX_QUEUE_SIZE - 1u));
        if (next == can1.tail) {
            can1.stats.rx_dropped++;
            continue;
        }
        can1.queue[can1.head] = msg;
        can1.head = next;
        can1.stats.rx_frames++;
    }
}

void CAN1_TxIrqHandler(void) {
    if (CAN_GetITStatus(CAN1, CAN_IT_TME) == RESET)
        return;
    CAN_ClearITPendingBit(CAN1, CAN_IT_TME);
}

void CAN1_SceIrqHandler(void) {
    if (CAN_GetITStatus(CAN1, CAN_IT_ERR) == RESET)
        return;
    can1_update_errors();
    CAN_ClearITPendingBit(CAN1, CAN_IT_ERR);
}

const tCanStats *CAN1_Stats(void) {
    return &can1.stats;
}
