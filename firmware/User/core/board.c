#include "board.h"

static void Board_GPIO_Init(void)
{
    GPIO_InitTypeDef gpio = {0};

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_AFIO | RCC_APB2Periph_GPIOA |
                           RCC_APB2Periph_GPIOB | RCC_APB2Periph_GPIOC |
                           RCC_APB2Periph_GPIOD, ENABLE);

    /* Keep the RS485 transceiver in receive mode and hold the hub in reset. */
    GPIO_ResetBits(XHUB_RS485_DE_PORT, XHUB_RS485_DE_PIN);
    Board_Hub_AssertReset();

    gpio.GPIO_Pin = XHUB_RS485_DE_PIN;
    gpio.GPIO_Speed = GPIO_Speed_50MHz;
    gpio.GPIO_Mode = GPIO_Mode_Out_PP;
    GPIO_Init(XHUB_RS485_DE_PORT, &gpio);

#ifdef XHUB_HW_V12
    /* R2 holds STB high at reset. Do not drive CAN until CAN1 is ready. */
    Board_CAN_Standby(true);
    gpio.GPIO_Pin = XHUB_CAN_STB_PIN;
    GPIO_Init(XHUB_CAN_STB_PORT, &gpio);
    /* TUSB320LA OUT1/OUT2 have external pull-ups. Never drive these nets. */
    gpio.GPIO_Mode = GPIO_Mode_IN_FLOATING;
    gpio.GPIO_Pin = GPIO_Pin_2;
    GPIO_Init(GPIOD, &gpio);
    gpio.GPIO_Pin = GPIO_Pin_12;
    GPIO_Init(GPIOC, &gpio);
    gpio.GPIO_Mode = GPIO_Mode_Out_PP;
#endif

    /* Keep U5 off while configuring EN and its active-low fault input. */
    GPIO_ResetBits(GPIOA, XHUB_EXT_PWR_EN_PIN);
    gpio.GPIO_Pin = XHUB_EXT_PWR_EN_PIN;
    GPIO_Init(GPIOA, &gpio);

    gpio.GPIO_Pin = XHUB_EXT_PWR_FAULT_PIN;
    gpio.GPIO_Mode = GPIO_Mode_IPU;
    GPIO_Init(GPIOA, &gpio);

    gpio.GPIO_Mode = GPIO_Mode_Out_PP;
    gpio.GPIO_Pin = XHUB_HUB_RESET_PIN;
    GPIO_Init(XHUB_HUB_RESET_PORT, &gpio);

    Board_Led_Set(DISABLE);
    GPIO_InitTypeDef led = {0};
    led.GPIO_Pin = XHUB_STATUS_LED_PIN;
    led.GPIO_Speed = GPIO_Speed_50MHz;
    led.GPIO_Mode = GPIO_Mode_Out_PP;
    GPIO_Init(XHUB_STATUS_LED_PORT, &led);
    Board_Led_Set(DISABLE);

    /* Set both peripheral maps while retaining SWD and releasing PB3/PB4. */
    AFIO->PCFR1 = (AFIO->PCFR1 & ~((3u << 4) | (3u << 13) | (7u << 24))) |
                  ((1u << 4) | (2u << 13) | (2u << 24));
    gpio.GPIO_Pin = XHUB_RS485_TX_PIN;
    gpio.GPIO_Mode = GPIO_Mode_AF_PP;
    GPIO_Init(XHUB_RS485_TX_PORT, &gpio);

    gpio.GPIO_Pin = XHUB_RS485_RX_PIN;
    // DE and /RE share a single control line. Keep RX at UART idle when RO is high impedance.
    gpio.GPIO_Mode = GPIO_Mode_IPU;
    GPIO_Init(XHUB_RS485_RX_PORT, &gpio);

    /* CAN1 remap 2 selects PB8/PB9, leaving PA11/PA12 for USB. */
    gpio.GPIO_Pin = XHUB_CAN_TX_PIN;
    gpio.GPIO_Mode = GPIO_Mode_AF_PP;
    GPIO_Init(XHUB_CAN_TX_PORT, &gpio);

    gpio.GPIO_Pin = XHUB_CAN_RX_PIN;
    gpio.GPIO_Mode = GPIO_Mode_IN_FLOATING;
    GPIO_Init(XHUB_CAN_RX_PORT, &gpio);
}

#ifdef XHUB_HW_V12
void Board_CAN_Standby(bool standby)
{
    GPIO_WriteBit(XHUB_CAN_STB_PORT, XHUB_CAN_STB_PIN, standby ? Bit_SET : Bit_RESET);
}
#endif

void Board_Init(void)
{
    Board_GPIO_Init();
}

void Board_ExtPower_Set(bool on)
{
    GPIO_WriteBit(GPIOA, XHUB_EXT_PWR_EN_PIN, on ? Bit_SET : Bit_RESET);
}

bool Board_ExtPower_HasFault(void)
{
    return GPIO_ReadInputDataBit(GPIOA, XHUB_EXT_PWR_FAULT_PIN) == Bit_RESET;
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
