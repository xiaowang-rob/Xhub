#include "board.h"

static void Board_GPIO_Init(void)
{
    GPIO_InitTypeDef gpio = {0};

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_AFIO | RCC_APB2Periph_GPIOA |
                           RCC_APB2Periph_GPIOB, ENABLE);

    /* Keep the RS485 transceiver in receive mode and hold the hub in reset. */
    GPIO_ResetBits(XHUB_RS485_DE_PORT, XHUB_RS485_DE_PIN);
    Board_Hub_AssertReset();

    gpio.GPIO_Pin = XHUB_RS485_DE_PIN;
    gpio.GPIO_Speed = GPIO_Speed_50MHz;
    gpio.GPIO_Mode = GPIO_Mode_Out_PP;
    GPIO_Init(XHUB_RS485_DE_PORT, &gpio);

    /* Hub reset (PB1) and status LED (PA0), both push-pull outputs. */
    gpio.GPIO_Pin = XHUB_HUB_RESET_PIN;
    GPIO_Init(XHUB_HUB_RESET_PORT, &gpio);

    Board_Led_Set(DISABLE);   /* PA0 high = LED off (active low) */
    GPIO_InitTypeDef led = {0};
    led.GPIO_Pin = XHUB_STATUS_LED_PIN;
    led.GPIO_Speed = GPIO_Speed_50MHz;
    led.GPIO_Mode = GPIO_Mode_Out_PP;
    GPIO_Init(XHUB_STATUS_LED_PORT, &led);
    Board_Led_Set(DISABLE);

    gpio.GPIO_Pin = XHUB_RS485_TX_PIN;
    gpio.GPIO_Mode = GPIO_Mode_AF_PP;
    GPIO_Init(XHUB_RS485_TX_PORT, &gpio);

    gpio.GPIO_Pin = XHUB_RS485_RX_PIN;
    gpio.GPIO_Mode = GPIO_Mode_IN_FLOATING;
    GPIO_Init(XHUB_RS485_RX_PORT, &gpio);

    /* CAN1 remap 2 selects PB8/PB9, leaving PA11/PA12 for USB. */
    GPIO_PinRemapConfig(GPIO_Remap2_CAN1, ENABLE);
    gpio.GPIO_Pin = XHUB_CAN_TX_PIN;
    gpio.GPIO_Mode = GPIO_Mode_AF_PP;
    GPIO_Init(XHUB_CAN_TX_PORT, &gpio);

    gpio.GPIO_Pin = XHUB_CAN_RX_PIN;
    gpio.GPIO_Mode = GPIO_Mode_IN_FLOATING;
    GPIO_Init(XHUB_CAN_RX_PORT, &gpio);
}

void Board_Init(void)
{
    Board_GPIO_Init();
}

void Board_RS485_SetTransmit(FunctionalState enable)
{
    GPIO_WriteBit(XHUB_RS485_DE_PORT, XHUB_RS485_DE_PIN,
                  enable ? Bit_SET : Bit_RESET);
}

void Board_Led_Set(FunctionalState on)
{
    GPIO_WriteBit(XHUB_STATUS_LED_PORT, XHUB_STATUS_LED_PIN,
                  on ? Bit_RESET : Bit_SET);
}

bool Board_Led_Get(void)
{
    /* Active low: output low means the LED is on. */
    return GPIO_ReadOutputDataBit(XHUB_STATUS_LED_PORT,
                                  XHUB_STATUS_LED_PIN) == Bit_RESET;
}

void Board_Hub_AssertReset(void)
{
    /* RESET_N is active low. */
    GPIO_ResetBits(XHUB_HUB_RESET_PORT, XHUB_HUB_RESET_PIN);
}

void Board_Hub_ReleaseReset(void)
{
    GPIO_SetBits(XHUB_HUB_RESET_PORT, XHUB_HUB_RESET_PIN);
}
