#include "core_app.h"
#include "dap_main.h"
#include "debug.h"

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

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOB | RCC_APB2Periph_AFIO, ENABLE);

    /* Keep the MCU programming SWD interface on PA13/PA14. */
    AFIO->PCFR1 = (AFIO->PCFR1 & ~(uint32_t)(7u << 24)) | (uint32_t)(2u << 24);

    /* Status LEDs: PB3 = connected, PB4 = target running, both active low. */
    GPIO_InitTypeDef led = {0};
    led.GPIO_Pin = GPIO_Pin_3 | GPIO_Pin_4;
    led.GPIO_Mode = GPIO_Mode_Out_PP;
    led.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_SetBits(GPIOB, led.GPIO_Pin);
    GPIO_Init(GPIOB, &led);

    /* USART3 and DMA1 CH2/CH3 belong to RS485. */
    chry_dap_init();
    Core_Init();

    while (1) {
        /* Keep the core running even when the DAP USB interface is offline. */
        if (usb_device_is_configured())
            chry_dap_handle();
        Core_Process();
    }
}
