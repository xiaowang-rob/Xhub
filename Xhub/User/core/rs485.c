// ============================================================
// rs485.c — RS485 半双工驱动（USART3 + DMA1_CH3/CH2）
//
// 发送：环形队列 -> DMA1_CH2 -> USART TC -> 释放 DE。
// 接收：DMA1_CH3 循环缓冲，应用通过 RS485_Read() 取走。
// ============================================================
#include "rs485.h"

#include <stddef.h>

#include "board.h"
#include "ch32v30x.h"

// ---------- 本板配置 ----------
#define RS485_RX_BUFFER_SIZE 8192U
#define RS485_TX_BUFFER_SIZE 2048U
#define RS485_TX_MASK (RS485_TX_BUFFER_SIZE - 1U)

_Static_assert((RS485_TX_BUFFER_SIZE & RS485_TX_MASK) == 0U,
               "RS485 TX ring size must be a power of two");

// ---------- 实例 ----------
static struct {
    volatile uint8_t rx_buf[RS485_RX_BUFFER_SIZE];
    uint32_t consumed, lost, peak;
    volatile uint32_t wraps;

    uint8_t tx_buf[RS485_TX_BUFFER_SIZE];
    volatile uint16_t tx_head;
    volatile uint16_t tx_tail;
    volatile uint16_t tx_dma_len;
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
    DMA_Cmd(DMA1_Channel2, DISABLE);
    DMA_ClearFlag(DMA1_FLAG_TC2);
    dma.DMA_PeripheralBaseAddr = (uint32_t)&USART3->DATAR;
    dma.DMA_MemoryBaseAddr = (uint32_t)&rs485.tx_buf[tail];
    dma.DMA_DIR = DMA_DIR_PeripheralDST;
    rs485.tx_dma_len = chunk;
    dma.DMA_BufferSize = chunk;
    dma.DMA_PeripheralInc = DMA_PeripheralInc_Disable;
    dma.DMA_MemoryInc = DMA_MemoryInc_Enable;
    dma.DMA_PeripheralDataSize = DMA_PeripheralDataSize_Byte;
    dma.DMA_MemoryDataSize = DMA_MemoryDataSize_Byte;
    dma.DMA_Mode = DMA_Mode_Normal;
    dma.DMA_Priority = DMA_Priority_High;
    dma.DMA_M2M = DMA_M2M_Disable;
    DMA_Init(DMA1_Channel2, &dma);

    // 先拉 DE，再启动 DMA；收发器建立时间按 1 us 留余量。
    Board_RS485_SetTransmit(ENABLE);
    USART_DMACmd(USART3, USART_DMAReq_Tx, ENABLE);
    DMA_Cmd(DMA1_Channel2, ENABLE);
}

// ---------- 对外接口 ----------
static uint32_t current_rate;
static uint8_t current_format;
uint32_t RS485_Baud(void) { return current_rate; }
uint8_t RS485_Format(void) { return current_format; }

_Static_assert((RS485_RX_BUFFER_SIZE & (RS485_RX_BUFFER_SIZE-1u)) == 0, "RX ring");
void RS485_DmaRxIrqHandler(void) {
    if (DMA_GetITStatus(DMA1_IT_TC3) != RESET) {
        DMA_ClearITPendingBit(DMA1_IT_TC3);
        ++rs485.wraps;
    }
}

// Main loop only. Retry if TC arrived during the counter snapshot.
// Service TC at least once per lap (18.2 ms at 4.5 Mbps).
static uint32_t produced(void) {
    for (;;) {
        uint32_t w = rs485.wraps;
        uint32_t left = DMA_GetCurrDataCounter(DMA1_Channel3);
        if (left && DMA_GetFlagStatus(DMA1_FLAG_TC3) == RESET && w == rs485.wraps)
            return w * RS485_RX_BUFFER_SIZE + RS485_RX_BUFFER_SIZE - left;
    }
}

void RS485_Diagnostics(uint32_t counters[6]) {
    counters[0] = rs485.wraps;
    counters[1] = rs485.stats.rx_overflows;
    counters[2] = rs485.lost;
    counters[3] = rs485.peak;
    counters[4] = rs485.stats.tx_dropped;
    counters[5] = rs485_tx_free();
}

// 0=8N1, 1=8E1, 2=8O1, 3=8N2. Change only on a quiescent bus.
uint8_t RS485_Configure(uint32_t rate, uint8_t format) {
    switch (rate) {
    case 1200: case 2400: case 4800: case 9600: case 19200: case 38400:
    case 57600: case 115200: case 230400: case 460800: case 921600:
    case 1000000: case 1500000: case 2000000:
    case 3000000: case 3600000: case 4000000:
    case 4235294: case 4500000: break;
    default: return 1;
    }
    if (format > 3) return 1;
    if (current_rate == rate && current_format == format) return 0;
    if (rs485.tx_active || rs485_tx_used() ||
        produced() != rs485.consumed) return 2;
    RCC_ClocksTypeDef clocks;
    RCC_GetClocksFreq(&clocks);
    uint32_t div = (clocks.PCLK1_Frequency + rate/2) / rate;
    if (div < 16 || div > 65535) return 1;
    uint16_t ctl = USART3->CTLR1 & ~(USART_CTLR1_UE | USART_CTLR1_M |
                                   USART_CTLR1_PCE | USART_CTLR1_PS);
    if (format == 1 || format == 2) ctl |= USART_CTLR1_M | USART_CTLR1_PCE;
    if (format == 2) ctl |= USART_CTLR1_PS;
    USART_Cmd(USART3, DISABLE);
    USART3->CTLR2 = (USART3->CTLR2 & ~USART_CTLR2_STOP) |
                    (format == 3 ? USART_CTLR2_STOP_1 : 0);
    USART3->BRR = div;
    USART3->CTLR1 = ctl | USART_CTLR1_UE;
    current_rate = rate;
    current_format = format;
    return 0;
}

void RS485_Init(uint32_t baudrate) {
    current_rate = baudrate;
    current_format = 0;
    USART_InitTypeDef usart = {0};
    DMA_InitTypeDef dma = {0};
    NVIC_InitTypeDef nvic = {0};

    RCC_APB1PeriphClockCmd(RCC_APB1Periph_USART3, ENABLE);
    RCC_AHBPeriphClockCmd(RCC_AHBPeriph_DMA1, ENABLE);
    USART_DeInit(USART3);

    usart.USART_BaudRate = baudrate;
    usart.USART_WordLength = USART_WordLength_8b;
    usart.USART_StopBits = USART_StopBits_1;
    usart.USART_Parity = USART_Parity_No;
    usart.USART_HardwareFlowControl = USART_HardwareFlowControl_None;
    usart.USART_Mode = USART_Mode_Rx | USART_Mode_Tx;
    USART_Init(USART3, &usart);

    // RX：循环 DMA
    DMA_DeInit(DMA1_Channel3);
    dma.DMA_PeripheralBaseAddr = (uint32_t)&USART3->DATAR;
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
    DMA_Init(DMA1_Channel3, &dma);

    rs485.consumed = rs485.wraps = rs485.lost = rs485.peak = 0U;
    rs485.tx_head = 0U;
    rs485.tx_tail = 0U;
    rs485.tx_active = false;
    rs485.tx_wait_tc = false;
    rs485.stats.rx_bytes = 0U;
    rs485.stats.rx_overflows = 0U;
    rs485.stats.tx_bytes = 0U;
    rs485.stats.tx_dropped = 0U;
    rs485.stats.tx_errors = 0U;

    USART_DMACmd(USART3, USART_DMAReq_Rx, ENABLE);
    DMA_ClearFlag(DMA1_FLAG_GL3);
    nvic.NVIC_IRQChannel = DMA1_Channel3_IRQn;
    nvic.NVIC_IRQChannelPreemptionPriority = 1;
    nvic.NVIC_IRQChannelSubPriority = 0;
    nvic.NVIC_IRQChannelCmd = ENABLE;
    NVIC_Init(&nvic);
    DMA_ITConfig(DMA1_Channel3, DMA_IT_TC, ENABLE);
    DMA_Cmd(DMA1_Channel3, ENABLE);
    USART_Cmd(USART3, ENABLE);
    USART_ClearFlag(USART3, USART_FLAG_TC);

    // 发送完成中断：DMA TC -> 等 USART TC -> 释放 DE
    nvic.NVIC_IRQChannel = DMA1_Channel2_IRQn;
    nvic.NVIC_IRQChannelPreemptionPriority = 1;
    nvic.NVIC_IRQChannelSubPriority = 0;
    nvic.NVIC_IRQChannelCmd = ENABLE;
    NVIC_Init(&nvic);
    DMA_ITConfig(DMA1_Channel2, DMA_IT_TC, ENABLE);

    nvic.NVIC_IRQChannel = USART3_IRQn;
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

    const uint32_t available = produced() - rs485.consumed;
    if (available > rs485.peak) rs485.peak = available;
    if (!available) return 0;
    if (available > RS485_RX_BUFFER_SIZE) {
        const uint32_t gap = available - RS485_RX_BUFFER_SIZE;
        ++rs485.stats.rx_overflows;
        rs485.lost += gap;
        rs485.consumed += gap;
    }
    uint32_t count = available > RS485_RX_BUFFER_SIZE ? RS485_RX_BUFFER_SIZE : available;
    if (count > capacity) count = capacity;
    for (uint32_t i = 0; i < count; ++i)
        data[i] = rs485.rx_buf[(rs485.consumed+i) & (RS485_RX_BUFFER_SIZE-1U)];
    // If DMA overtook the reader during copy, only the overwritten prefix
    // is suspect. Keep the verified suffix so a full ring can drain under load.
    const uint32_t after = produced() - rs485.consumed;
    if (after > RS485_RX_BUFFER_SIZE) {
        const uint32_t gap = after - RS485_RX_BUFFER_SIZE;
        ++rs485.stats.rx_overflows;
        rs485.lost += gap;
        rs485.consumed += gap;
        if (gap >= count) return 0;
        count -= gap;
        for (uint32_t i = 0; i < count; ++i) data[i] = data[i+gap];
    }
    rs485.consumed += count;
    rs485.stats.rx_bytes += count;
    return (uint16_t)count;
}

uint8_t RS485_TxState(void) {
    return (rs485.tx_active ? 1u : 0u) |
           (rs485.tx_wait_tc ? 2u : 0u) |
           (GPIO_ReadOutputDataBit(XHUB_RS485_DE_PORT, XHUB_RS485_DE_PIN) ? 4u : 0u);
}

void RS485_Task(void) {
    // DMA 阶段由中断推进；这里只处理“本该启动但被延迟”的队列。
    if (!rs485.tx_active && rs485_tx_used() > 0U) {
        rs485.tx_active = true;
        rs485_start_dma();
    }
}

void RS485_DmaTxIrqHandler(void) {
    if (DMA_GetITStatus(DMA1_IT_TC2) == RESET)
        return;
    DMA_ClearITPendingBit(DMA1_IT_TC2);
    DMA_Cmd(DMA1_Channel2, DISABLE);

    // 本段 DMA 已发完，但最后一个字节可能还在移位寄存器里。
    rs485.tx_wait_tc = true;
    USART_ITConfig(USART3, USART_IT_TC, ENABLE);
}

void RS485_UsartIrqHandler(void) {
    if (USART_GetITStatus(USART3, USART_IT_TC) == RESET)
        return;
    USART_ClearITPendingBit(USART3, USART_IT_TC);
    USART_ITConfig(USART3, USART_IT_TC, DISABLE);

    rs485.tx_wait_tc = false;

    // 本段已真正发完，推进 tail。
    uint16_t tail = rs485.tx_tail;
    // Only retire the bytes assigned to the completed DMA transfer.
    const uint16_t chunk = rs485.tx_dma_len;
    rs485.stats.tx_bytes += chunk;
    rs485.tx_tail = (uint16_t)((tail + chunk) & RS485_TX_MASK);

    if (rs485.tx_tail != rs485.tx_head) {
        rs485_start_dma();
    } else {
        USART_DMACmd(USART3, USART_DMAReq_Tx, DISABLE);
        Board_RS485_SetTransmit(DISABLE);
        rs485.tx_active = false;
    }
}

const tRs485Stats *RS485_Stats(void) {
    return &rs485.stats;
}
