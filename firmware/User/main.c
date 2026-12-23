#include <stddef.h>
#include <string.h>

#include "core_app.h"
#include "board.h"
#include "bsp_usb.h"
#include "DAP_config.h"
#include "DAP.h"
#include "dap_main.h"
#include "debug.h"
#include "usb_def.h"

extern uint8_t cmsisdap_descriptor[];

#define XHUB_DAP_USB_MAX_POWER_MA 100u
#define XHUB_DAP_ACTIVITY_MS 150u
#define XHUB_DAP_ERROR_MS 1400u

static bool dap_connected;
static bool dap_activity;
static uint32_t dap_activity_at;
static uint32_t dap_activity_started;
static bool dap_error;
static uint32_t dap_error_at;

uint32_t __real_DAP_ExecuteCommand(const uint8_t *request, uint8_t *response);

uint32_t __wrap_DAP_ExecuteCommand(const uint8_t *request, uint8_t *response)
{
    const uint8_t command = request[0];
    const uint32_t result = __real_DAP_ExecuteCommand(request, response);

    switch (command) {
    case ID_DAP_Connect:
        dap_connected = response[1] != DAP_PORT_DISABLED;
        dap_activity = false;
        dap_error = !dap_connected;
        dap_error_at = bsp_usb_millis();
        break;
    case ID_DAP_Disconnect:
        dap_connected = false;
        dap_activity = false;
        break;
    case ID_DAP_Transfer:
    case ID_DAP_TransferBlock:
    case ID_DAP_ExecuteCommands:
        if (dap_connected) {
            const uint32_t now = bsp_usb_millis();
            if (!dap_activity)
                dap_activity_started = now;
            dap_activity = true;
            dap_activity_at = now;
            /* Transfer and TransferBlock use different response count widths. */
            if ((command == ID_DAP_Transfer && response[2] != DAP_TRANSFER_OK) ||
                (command == ID_DAP_TransferBlock && response[3] != DAP_TRANSFER_OK)) {
                if (!dap_error)
                    dap_error_at = now;
                dap_error = true;
            }
        }
        break;
    default:
        break;
    }
    return result;
}

static void dap_led_task(void)
{
    const uint32_t now = bsp_usb_millis();
    const bool configured = usb_device_is_configured();
    if (!configured) {
        dap_connected = false;
        dap_activity = false;
        dap_error = false;
    }

    if (dap_activity && now - dap_activity_at >= XHUB_DAP_ACTIVITY_MS)
        dap_activity = false;

    if (dap_error && now - dap_error_at >= XHUB_DAP_ERROR_MS)
        dap_error = false;

    const bool link_on = dap_connected ||
                         (configured ? now % 2000u < 100u : now % 1000u < 500u);
    const bool blink_on = (now - dap_activity_started) / XHUB_DAP_ACTIVITY_MS % 2u == 0u;
    const uint32_t error_phase = now - dap_error_at;
    const bool activity_on = dap_error
        ? (error_phase < 100u || (error_phase >= 200u && error_phase < 300u))
        : (dap_activity && blink_on);
    GPIO_WriteBit(XHUB_DAP_LED_PORT, XHUB_DAP_LINK_PIN, link_on ? Bit_RESET : Bit_SET);
    GPIO_WriteBit(XHUB_DAP_LED_PORT, XHUB_DAP_ACTIVITY_PIN, activity_on ? Bit_RESET : Bit_SET);
}

static void dap_usb_set_product_name(void)
{
    static const char name[] = "XHub CMSIS-DAP";
    const size_t name_desc_length = 2u * sizeof(name);
    const uint8_t product_index =
        cmsisdap_descriptor[offsetof(struct usb_device_descriptor, iProduct)];
    uint8_t *product = cmsisdap_descriptor;
    uint8_t string_index = 0;

    if (product_index == 0)
        return;

    while (product[0] >= 2u) {
        if (product[1] == USB_DESCRIPTOR_TYPE_STRING && string_index++ == product_index)
            break;
        product += product[0];
    }

    if (product[0] < name_desc_length)
        return;

    uint8_t *suffix = product + product[0];
    uint8_t *end = suffix;
    while (end[0] >= 2u)
        end += end[0];

    memmove(product + name_desc_length, suffix, (size_t)(end - suffix) + 1u);
    product[0] = (uint8_t)name_desc_length;
    for (size_t i = 0; i < sizeof(name) - 1u; i++) {
        product[2u + 2u * i] = (uint8_t)name[i];
        product[3u + 2u * i] = 0;
    }
}

/* USBHS PHY PLL uses a 4 MHz reference from the 8 MHz HSE. */
static void USBHS_RCC_Init(void)
{
    RCC_USBCLK48MConfig(RCC_USBCLK48MCLKSource_USBPHY);
    RCC_USBHSPLLCLKConfig(RCC_HSBHSPLLCLKSource_HSE);
    RCC_USBHSConfig(RCC_USBPLL_Div2);
    RCC_USBHSPLLCKREFCLKConfig(RCC_USBHSPLLCKREFCLK_4M);
    RCC_USBHSPHYPLLALIVEcmd(ENABLE);
    RCC_AHBPeriphClockCmd(RCC_AHBPeriph_USBHS, ENABLE);
}

void usb_dc_low_level_init(void)
{
    /* CherryDAP fills the serial string before this hook attaches USB. */
    dap_usb_set_product_name();
    USBHS_RCC_Init();
    NVIC_EnableIRQ(USBHS_IRQn);
}

int main(void)
{
    NVIC_PriorityGroupConfig(NVIC_PriorityGroup_2);
    SystemCoreClockUpdate();
    Delay_Init();

#ifdef XHUB_HW_V12
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_GPIOB | RCC_APB2Periph_AFIO, ENABLE);
#else
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOB | RCC_APB2Periph_AFIO, ENABLE);
#endif

    /* Keep the MCU programming SWD interface on PA13/PA14. */
    AFIO->PCFR1 = (AFIO->PCFR1 & ~(uint32_t)(7u << 24)) | (uint32_t)(2u << 24);

    /* Status LEDs: connected and SWD activity, both active low. */
    GPIO_InitTypeDef led = {0};
    led.GPIO_Pin = XHUB_DAP_LINK_PIN | XHUB_DAP_ACTIVITY_PIN;
    led.GPIO_Mode = GPIO_Mode_Out_PP;
    led.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_SetBits(XHUB_DAP_LED_PORT, led.GPIO_Pin);
    GPIO_Init(XHUB_DAP_LED_PORT, &led);

    /* USART3 and DMA1 CH2/CH3 belong to RS485. */
    /* The first configuration follows the device descriptor in CherryDAP's table. */
    cmsisdap_descriptor[USB_SIZEOF_DEVICE_DESC +
                        offsetof(struct usb_configuration_descriptor, bMaxPower)] =
        USB_CONFIG_POWER_MA(XHUB_DAP_USB_MAX_POWER_MA);
    chry_dap_init();
    Core_Init();

    while (1) {
        /* Keep the core running even when the DAP USB interface is offline. */
        if (usb_device_is_configured())
            chry_dap_handle();
        dap_led_task();
        Core_Process();
    }
}
