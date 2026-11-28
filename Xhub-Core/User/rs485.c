// ============================================================
// rs485.c — RS485 半双工驱动（USART2 + DMA1_CH6/CH7）
//
// 发送：环形队列 -> DMA1_CH7 -> USART TC -> 释放 DE。
// 接收：DMA1_CH6 循环缓冲，应用通过 RS485_Read() 取走。
// ============================================================
#include "rs485.h"

#include <stddef.h>

#include "board.h"
#include "ch32f20x.h"

// ---------- 本板配置 ----------
#define RS485_RX_BUFFER_SIZE 512U
#define RS485_TX_BUFFER_SIZE 1024U
#define RS485_TX_MASK (RS485_TX_BUFFER_SIZE - 1U)

_Static_assert((RS485_TX_BUFFER_SIZE & RS485_TX_MASK) == 0U,
               "RS485 TX ring size must be a power of two");

// ---------- 实例 ----------
static struct {
    uint8_t rx_buf[RS485_RX_BUFFER_SIZE];
    uint16_t rx_read_pos;

    uint8_t tx_buf[RS485_TX_BUFFER_SIZE];
    volatile uint16_t tx_head;
    volatile uint16_t tx_tail;
    volatile bool tx_active;
    volatile bool tx_wait_tc; // DMA 已完成，等待 USART TC

    tRs485Stats stats;
} rs485;

// ---------- 内部函数 ----------
static uint16_t rs485_tx_used(void) {
    return (uint16_t)((rs485.tx_head - rs485.tx_tail) & RS485_TX_MASK);
}

static uint16_t rs485_tx_free(void) {
    return (uint16_t)(RS485_TX_BUFFER_SIZE - 1U - rs485_tx_used());
}

// 从环形队列取一段连续数据启动 DMA。回绕时只发到缓冲尾部，剩余下一轮。
static void rs485_start_dma(void) {
    uint16_t tail = rs485.tx_tail;
    uint16_t head = rs485.tx_head;
    uint16_t chunk;

    if (tail < head) {
        chunk = (uint16_t)(head - tail);
    } else {
        chunk = (uint16_t)(RS485_TX_BUFFER_SIZE - tail);
    }
    if (chunk == 0U) {
        rs485.tx_active = false;
        return;
    }

    DMA_InitTypeDef dma = {0};
    DMA_Cmd(DMA1_Channel7, DISABLE);
    DMA_ClearFlag(DMA1_FLAG_TC7);
    dma.DMA_PeripheralBaseAddr = (uint32_t)&USART2->DATAR;
    dma.DMA_MemoryBaseAddr = (uint32_t)&rs485.tx_buf[tail];
    dma.DMA_DIR = DMA_DIR_PeripheralDST;
    dma.DMA_BufferSize = chunk;
    dma.DMA_PeripheralInc = DMA_PeripheralInc_Disable;
    dma.DMA_MemoryInc = DMA_MemoryInc_Enable;
    dma.DMA_PeripheralDataSize = DMA_PeripheralDataSize_Byte;
    dma.DMA_MemoryDataSize = DMA_MemoryDataSize_Byte;
    dma.DMA_Mode = DMA_Mode_Normal;
    dma.DMA_Priority = DMA_Priority_High;
    dma.DMA_M2M = DMA_M2M_Disable;
    DMA_Init(DMA1_Channel7, &dma);

    // 先拉 DE，再启动 DMA；收发器建立时间按 1 us 留余量。
    Board_RS485_SetTransmit(ENABLE);
    USART_DMACmd(USART2, USART_DMAReq_Tx, ENABLE);
    DMA_Cmd(DMA1_Channel7, ENABLE);
}

// ---------- 对外接口 ----------
void RS485_Init(uint32_t baudrate) {
    USART_InitTypeDef usart = {0};
    DMA_InitTypeDef dma = {0};
    NVIC_InitTypeDef nvic = {0};

    RCC_APB1PeriphClockCmd(RCC_APB1Periph_USART2, ENABLE);
    RCC_AHBPeriphClockCmd(RCC_AHBPeriph_DMA1, ENABLE);
    USART_DeInit(USART2);

    usart.USART_BaudRate = baudrate;
    usart.USART_WordLength = USART_WordLength_8b;
    usart.USART_StopBits = USART_StopBits_1;
    usart.USART_Parity = USART_Parity_No;
    usart.USART_HardwareFlowControl = USART_HardwareFlowControl_None;
    usart.USART_Mode = USART_Mode_Rx | USART_Mode_Tx;
    USART_Init(USART2, &usart);

    // RX：循环 DMA
    DMA_DeInit(DMA1_Channel6);
    dma.DMA_PeripheralBaseAddr = (uint32_t)&USART2->DATAR;
    dma.DMA_MemoryBaseAddr = (uint32_t)rs485.rx_buf;
    dma.DMA_DIR = DMA_DIR_PeripheralSRC;
    dma.DMA_BufferSize = RS485_RX_BUFFER_SIZE;
    dma.DMA_PeripheralInc = DMA_PeripheralInc_Disable;
    dma.DMA_MemoryInc = DMA_MemoryInc_Enable;
    dma.DMA_PeripheralDataSize = DMA_PeripheralDataSize_Byte;
    dma.DMA_MemoryDataSize = DMA_MemoryDataSize_Byte;
    dma.DMA_Mode = DMA_Mode_Circular;
    dma.DMA_Priority = DMA_Priority_VeryHigh;
    dma.DMA_M2M = DMA_M2M_Disable;
    DMA_Init(DMA1_Channel6, &dma);

    rs485.rx_read_pos = 0U;
    rs485.tx_head = 0U;
    rs485.tx_tail = 0U;
    rs485.tx_active = false;
    rs485.tx_wait_tc = false;
    rs485.stats.rx_bytes = 0U;
    rs485.stats.rx_overflows = 0U;
    rs485.stats.tx_bytes = 0U;
    rs485.stats.tx_dropped = 0U;
    rs485.stats.tx_errors = 0U;

    USART_DMACmd(USART2, USART_DMAReq_Rx, ENABLE);
    DMA_Cmd(DMA1_Channel6, ENABLE);
    USART_Cmd(USART2, ENABLE);
    USART_ClearFlag(USART2, USART_FLAG_TC);

    // 发送完成中断：DMA TC -> 等 USART TC -> 释放 DE
    nvic.NVIC_IRQChannel = DMA1_Channel7_IRQn;
    nvic.NVIC_IRQChannelPreemptionPriority = 1;
    nvic.NVIC_IRQChannelSubPriority = 0;
    nvic.NVIC_IRQChannelCmd = ENABLE;
    NVIC_Init(&nvic);
    DMA_ITConfig(DMA1_Channel7, DMA_IT_TC, ENABLE);

    nvic.NVIC_IRQChannel = USART2_IRQn;
    nvic.NVIC_IRQChannelPreemptionPriority = 2;
    NVIC_Init(&nvic);

    Board_RS485_SetTransmit(DISABLE);
}

bool RS485_Send(const uint8_t *data, uint16_t len) {
    if (data == NULL || len == 0U)
        return false;
    if (len > rs485_tx_free()) {
        rs485.stats.tx_dropped += len;
        return false;
    }

    uint16_t head = rs485.tx_head;
    for (uint16_t i = 0U; i < len; ++i) {
        rs485.tx_buf[head] = data[i];
        head = (uint16_t)((head + 1U) & RS485_TX_MASK);
    }
    rs485.tx_head = head;

    if (!rs485.tx_active) {
        rs485.tx_active = true;
        rs485_start_dma();
    }
    return true;
}

uint16_t RS485_Read(uint8_t *data, uint16_t capacity) {
    if (data == NULL || capacity == 0U)
        return 0U;

    uint16_t write_pos =
        (uint16_t)(RS485_RX_BUFFER_SIZE - DMA_GetCurrDataCounter(DMA1_Channel6));
    if (write_pos == RS485_RX_BUFFER_SIZE)
        write_pos = 0U;

    uint16_t count;
    if (write_pos >= rs485.rx_read_pos) {
        count = (uint16_t)(write_pos - rs485.rx_read_pos);
    } else {
        count = (uint16_t)(RS485_RX_BUFFER_SIZE - rs485.rx_read_pos +
                           write_pos);
    }

    // 读写指针重合时无法区分“空”和“满”：保守按空处理，避免重复读。
    if (count > capacity)
        count = capacity;

    for (uint16_t i = 0U; i < count; ++i) {
        data[i] = rs485.rx_buf[rs485.rx_read_pos];
        rs485.rx_read_pos =
            (uint16_t)((rs485.rx_read_pos + 1U) % RS485_RX_BUFFER_SIZE);
    }
    rs485.stats.rx_bytes += count;
    return count;
}

void RS485_Task(void) {
    // DMA 阶段由中断推进；这里只处理“本该启动但被延迟”的队列。
    if (!rs485.tx_active && rs485_tx_used() > 0U) {
        rs485.tx_active = true;
        rs485_start_dma();
    }
}

void RS485_DmaTxIrqHandler(void) {
    if (DMA_GetITStatus(DMA1_IT_TC7) == RESET)
        return;
    DMA_ClearITPendingBit(DMA1_IT_TC7);
    DMA_Cmd(DMA1_Channel7, DISABLE);

    // 本段 DMA 已发完，但最后一个字节可能还在移位寄存器里。
    rs485.tx_wait_tc = true;
    USART_ITConfig(USART2, USART_IT_TC, ENABLE);
}

void RS485_UsartIrqHandler(void) {
    if (USART_GetITStatus(USART2, USART_IT_TC) == RESET)
        return;
    USART_ClearITPendingBit(USART2, USART_IT_TC);
    USART_ITConfig(USART2, USART_IT_TC, DISABLE);

    rs485.tx_wait_tc = false;

    // 本段已真正发完，推进 tail。
    uint16_t tail = rs485.tx_tail;
    uint16_t head = rs485.tx_head;
    uint16_t chunk;
    if (tail < head) {
        chunk = (uint16_t)(head - tail);
    } else {
        chunk = (uint16_t)(RS485_TX_BUFFER_SIZE - tail);
    }
    rs485.stats.tx_bytes += chunk;
    rs485.tx_tail = (uint16_t)((tail + chunk) & RS485_TX_MASK);

    if (rs485.tx_tail != rs485.tx_head) {
        rs485_start_dma();
    } else {
        USART_DMACmd(USART2, USART_DMAReq_Tx, DISABLE);
        Board_RS485_SetTransmit(DISABLE);
        rs485.tx_active = false;
    }
}

const tRs485Stats *RS485_Stats(void) {
    return &rs485.stats;
}
