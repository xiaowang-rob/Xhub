#ifndef XHUB_BOARD_H
#define XHUB_BOARD_H

#include <stdbool.h>

#include "ch32v30x.h"

/* X Hub schematic baseline, CH32V307RCT6 (LQFP64). */
#define XHUB_RS485_TX_PORT       GPIOC
#define XHUB_RS485_TX_PIN        GPIO_Pin_10
#define XHUB_RS485_RX_PORT       GPIOC
#define XHUB_RS485_RX_PIN        GPIO_Pin_11
#ifdef XHUB_HW_V12
#define XHUB_RS485_DE_PORT       GPIOA
#define XHUB_RS485_DE_PIN        GPIO_Pin_15
#define XHUB_CAN_STB_PORT        GPIOA
#define XHUB_CAN_STB_PIN         GPIO_Pin_0
#define XHUB_STATUS_LED_PORT     GPIOA
#define XHUB_STATUS_LED_PIN      GPIO_Pin_10
#define XHUB_DAP_LED_PORT        GPIOA
#define XHUB_DAP_LINK_PIN        GPIO_Pin_9
#define XHUB_DAP_ACTIVITY_PIN    GPIO_Pin_8
void Board_CAN_Standby(bool standby);
uint8_t Board_TypeC_Status(void);
#else
#define XHUB_DAP_LED_PORT        GPIOB
#define XHUB_DAP_LINK_PIN        GPIO_Pin_3
#define XHUB_DAP_ACTIVITY_PIN    GPIO_Pin_4
#define XHUB_RS485_DE_PORT       GPIOC
#define XHUB_RS485_DE_PIN        GPIO_Pin_12
#define XHUB_STATUS_LED_PORT     GPIOD
#define XHUB_STATUS_LED_PIN      GPIO_Pin_2
#endif

#define XHUB_CAN_TX_PORT         GPIOB
#define XHUB_CAN_TX_PIN          GPIO_Pin_9
#define XHUB_CAN_RX_PORT         GPIOB
#define XHUB_CAN_RX_PIN          GPIO_Pin_8

/* Hub reset and board status LED are active low. */
#define XHUB_HUB_RESET_PORT      GPIOC
#define XHUB_HUB_RESET_PIN       GPIO_Pin_0

#define XHUB_EXT_PWR_EN_PIN      GPIO_Pin_4
#define XHUB_EXT_PWR_FAULT_PIN   GPIO_Pin_5

/* USB2514B RESET_N timing (datasheet: >=1 us low, ~500 us until operational). */
#define XHUB_HUB_RESET_HOLD_MS   10u
#define XHUB_HUB_STARTUP_US      600u

void Board_Init(void);
void Board_ExtPower_Set(bool on);
bool Board_ExtPower_HasFault(void);
void Board_RS485_SetTransmit(FunctionalState enable);
void Board_Led_Set(FunctionalState on);
bool Board_Led_Get(void);
void Board_Hub_AssertReset(void);
void Board_Hub_ReleaseReset(void);

#endif
