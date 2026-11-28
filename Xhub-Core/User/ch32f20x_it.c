/********************************** (C) COPYRIGHT *******************************
* File Name          : ch32f20x_it.c
* Author             : WCH
* Version            : V1.0.0
* Date               : 2021/08/08
* Description        : Main Interrupt Service Routines.
*********************************************************************************
* Copyright (c) 2021 Nanjing Qinheng Microelectronics Co., Ltd.
* Attention: This software (modified or not) and binary are used for 
* microcontroller manufactured by Nanjing Qinheng Microelectronics.
*******************************************************************************/
#include "ch32f20x_it.h"
#include "can_bus.h"
#include "rs485.h"


/*********************************************************************
 * @fn      NMI_Handler
 *
 * @brief   This function handles NMI exception.
 *
 * @return  none
 */
void NMI_Handler(void)
{
  while (1)
  {
  }	
}

/*********************************************************************
 * @fn      HardFault_Handler
 *
 * @brief   This function handles Hard Fault exception.
 *
 * @return  none
 */
void HardFault_Handler(void)
{
  NVIC_SystemReset();  
  while (1)
  {
  }
}

/*********************************************************************
 * @fn      MemManage_Handler
 *
 * @brief   This function handles Memory Manage exception.
 *
 * @return  none
 */
void MemManage_Handler(void)
{
  while (1)
  {
  }
}

/*********************************************************************
 * @fn      BusFault_Handler
 *
 * @brief   This function handles Bus Fault exception.
 *
 * @return  none
 */
void BusFault_Handler(void)
{
  while (1)
  {
  }
}

/*********************************************************************
 * @fn      UsageFault_Handler
 *
 * @brief   This function handles Usage Fault exception.
 *
 * @return  none
 */
void UsageFault_Handler(void)
{
  while (1)
  {
  }
}

/*********************************************************************
 * @fn      SVC_Handler
 *
 * @brief   This function handles SVCall exception.
 *
 * @return  none
 */
void SVC_Handler(void)
{
  while (1)
  {
  }
}

/*********************************************************************
 * @fn      DebugMon_Handler
 *
 * @brief   This function handles Debug Monitor exception.
 *
 * @return  none
 */
void DebugMon_Handler(void)
{
  while (1)
  {
  }
}

/*********************************************************************
 * @fn      PendSV_Handler
 *
 * @brief   This function handles PendSVC exception.
 *
 * @return  none
 */
void PendSV_Handler(void)
{
  while (1)
  {
  }
}

/*********************************************************************
 * Peripheral interrupt placeholders
 *
 * These handlers are intentionally empty for now. The corresponding NVIC
 * interrupts are NOT enabled yet, so they cannot fire. When a driver starts
 * using its interrupt, fill the matching handler here and clear the source
 * flag inside it, otherwise the CPU will re-enter immediately.
 *********************************************************************/
void USART2_IRQHandler(void)
{
    RS485_UsartIrqHandler();
}

void USB_LP_CAN1_RX0_IRQHandler(void)
{
    CAN1_RxIrqHandler();
}

void USB_HP_CAN1_TX_IRQHandler(void)
{
    CAN1_TxIrqHandler();
}

void CAN1_RX1_IRQHandler(void)
{
}

void CAN1_SCE_IRQHandler(void)
{
    CAN1_SceIrqHandler();
}

void DMA1_Channel6_IRQHandler(void)
{
}

void DMA1_Channel7_IRQHandler(void)
{
    RS485_DmaTxIrqHandler();
}

/* Provided by BSP/usb/bsp_usb.c (TinyUSB interrupt entry). */
extern void BSP_USB_IRQHandler(void);

void USBFS_IRQHandler(void)
{
  BSP_USB_IRQHandler();
}

/* Free-running millisecond tick.
 *
 * NOTE: Delay_Us()/Delay_Ms() in Debug/debug.c still drive SysTick in polling
 * mode and keep the tick interrupt disabled. Enable TICKINT only after the
 * delay implementation is moved off SysTick (e.g. to a TIM or DWT). */
volatile uint32_t g_systick_ms = 0;

/*********************************************************************
 * @fn      SysTick_Handler
 *
 * @brief   This function handles SysTick Handler.
 *
 * @return  none
 */
void SysTick_Handler(void)
{
  g_systick_ms++;
}

