#ifndef XHUB_BOARD_H
#define XHUB_BOARD_H

#include <stdbool.h>

#include "ch32f20x.h"

/* X Hub V1 MCU pin map. */
#define XHUB_RS485_TX_PORT       GPIOA
#define XHUB_RS485_TX_PIN        GPIO_Pin_2
#define XHUB_RS485_RX_PORT       GPIOA
#define XHUB_RS485_RX_PIN        GPIO_Pin_3
#define XHUB_RS485_DE_PORT       GPIOB
#define XHUB_RS485_DE_PIN        GPIO_Pin_0

#define XHUB_CAN_TX_PORT         GPIOB
#define XHUB_CAN_TX_PIN          GPIO_Pin_9
#define XHUB_CAN_RX_PORT         GPIOB
#define XHUB_CAN_RX_PIN          GPIO_Pin_8

/* CH32F203C8T6 (LQFP48) has no PC0/PC1: hub reset on PB1, LED on PA0. */
#define XHUB_HUB_RESET_PORT      GPIOB
#define XHUB_HUB_RESET_PIN       GPIO_Pin_1
#define XHUB_STATUS_LED_PORT     GPIOA
#define XHUB_STATUS_LED_PIN      GPIO_Pin_0

/* USB2514B RESET_N timing (datasheet: >=1 us low, ~500 us until operational). */
#define XHUB_HUB_RESET_HOLD_MS   10u
#define XHUB_HUB_STARTUP_US      600u

void Board_Init(void);
void Board_RS485_SetTransmit(FunctionalState enable);
void Board_Led_Set(FunctionalState on);
bool Board_Led_Get(void);
void Board_Hub_AssertReset(void);
void Board_Hub_ReleaseReset(void);

#endif
