#include "dap_main.h"
#include "debug.h"
#include "usb2uart.h"

/* USBHS 时钟：HSE 8 MHz -> USBHS PLL -> USB 48 MHz（与系统主频无关）。 */
static void USBHS_RCC_Init(void)
{
    RCC_USBCLK48MConfig(RCC_USBCLK48MCLKSource_USBPHY);
    RCC_USBHSPLLCLKConfig(RCC_HSBHSPLLCLKSource_HSE);
    RCC_USBHSConfig(RCC_USBPLL_Div3);
    RCC_USBHSPLLCKREFCLKConfig(RCC_USBHSPLLCKREFCLK_4M);
    RCC_USBHSPHYPLLALIVEcmd(ENABLE);
    RCC_AHBPeriphClockCmd(RCC_AHBPeriph_USBHS, ENABLE);
}

void usb_dc_low_level_init(void)
{
    USBHS_RCC_Init();
    NVIC_EnableIRQ(USBHS_IRQn);
}

int main(void)
{
    NVIC_PriorityGroupConfig(NVIC_PriorityGroup_2);
    SystemCoreClockUpdate();
    Delay_Init();

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_AFIO, ENABLE);

    /* 释放 PA15（JTDI）作目标 NRST，同时保留 PA13/PA14 的 SWD，
     * 否则 DAP 自身的 1x4 烧录排针会失效。 */
    AFIO->PCFR1 = (AFIO->PCFR1 & ~(uint32_t)(7u << 24)) | (uint32_t)(2u << 24);

    /* Status LEDs: PA0 = connected, PA1 = target running, both active low. */
    GPIO_InitTypeDef led = {0};
    led.GPIO_Pin = GPIO_Pin_0 | GPIO_Pin_1;
    led.GPIO_Mode = GPIO_Mode_Out_PP;
    led.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(GPIOA, &led);
    GPIO_SetBits(GPIOA, GPIO_Pin_0 | GPIO_Pin_1);

    uartx_preinit();
    chry_dap_init();
    while (!usb_device_is_configured()) {
    }

    while (1) {
        chry_dap_handle();
        chry_dap_usb2uart_handle();
    }
}
