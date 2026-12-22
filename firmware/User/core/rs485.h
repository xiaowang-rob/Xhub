#ifndef XHUB_RS485_H
#define XHUB_RS485_H

#include <stdbool.h>
#include <stdint.h>

// RS485 半双工驱动（USART3 + DMA1_CH3 接收 / DMA1_CH2 发送）
//
// 发送为非阻塞：数据先进入环形队列，DMA 发完后等 USART TC 再释放 DE。
// 接收走 DMA 循环缓冲，应用通过 RS485_Read() 取走数据。

typedef struct {
    uint32_t rx_bytes;      // 已读出的字节数
    uint32_t rx_overflows;  // DMA 覆盖未读数据的次数
    uint32_t tx_bytes;      // 已发送字节数
    uint32_t tx_dropped;    // 队列满被丢弃的字节数
    uint32_t tx_errors;     // DMA/USART 启动或完成异常次数
} tRs485Stats;

uint32_t RS485_Baud(void);
uint8_t RS485_Format(void);
uint8_t RS485_Configure(uint32_t rate, uint8_t format);
void RS485_Init(uint32_t baudrate);

// 非阻塞入队；返回 false 表示参数非法或队列空间不足（整包丢弃）。
bool RS485_Send(const uint8_t *data, uint16_t len);

// 从接收缓冲取数据；返回实际拷贝字节数。
uint16_t RS485_Read(uint8_t *data, uint16_t capacity);

// 主循环调用：处理发送队列的续传与 DE 状态收尾。
void RS485_Task(void);
uint8_t RS485_TxState(void);

// DMA1_CH2 / USART3 中断入口（由 ch32v30x_it.c 调用）。
void RS485_DmaRxIrqHandler(void);
void RS485_Diagnostics(uint32_t counters[6]);
void RS485_DmaTxIrqHandler(void);
void RS485_UsartIrqHandler(void);

const tRs485Stats *RS485_Stats(void);

#endif
