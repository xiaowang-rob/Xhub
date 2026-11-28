#include "bsp_usb.h"

#include "ch32f20x.h"
#include "ch32f20x_it.h"
#include "tusb.h"

/* TODO: replace with the production VID/PID before release. 0x1209/0x0001 is
 * the pid.codes test allocation, suitable only for bring-up. */
#define XHUB_USB_VID 0x1209u
#define XHUB_USB_PID 0x0001u

enum {
    STR_LANG = 0,
    STR_MANUFACTURER,
    STR_PRODUCT,
    STR_SERIAL,
    STR_CONFIG,
    STR_VENDOR,
};

static const tusb_desc_device_t device_desc = {
    .bLength = sizeof(tusb_desc_device_t),
    .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200,
    .bDeviceClass = TUSB_CLASS_VENDOR_SPECIFIC,
    .bDeviceSubClass = 0,
    .bDeviceProtocol = 0,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = XHUB_USB_VID,
    .idProduct = XHUB_USB_PID,
    .bcdDevice = 0x0100,
    .iManufacturer = STR_MANUFACTURER,
    .iProduct = STR_PRODUCT,
    .iSerialNumber = STR_SERIAL,
    .bNumConfigurations = 1,
};

static const uint8_t config_desc[] = {
    TUD_CONFIG_DESCRIPTOR(1, 1, STR_CONFIG,
                          TUD_CONFIG_DESC_LEN + TUD_VENDOR_DESC_LEN,
                          TUSB_DESC_CONFIG_ATT_SELF_POWERED, 100),
    TUD_VENDOR_DESCRIPTOR(0, STR_VENDOR, 0x01, 0x81, 64),
};

bool bsp_usb_init(void)
{
    const tusb_rhport_init_t init = {
        .role = TUSB_ROLE_DEVICE,
        .speed = TUSB_SPEED_FULL,
    };
    return tusb_init(0, &init);
}

void bsp_usb_task(void)
{
    tud_task_ext(0, false);
}

void BSP_USB_IRQHandler(void)
{
    tusb_int_handler(0, true);
}

bool bsp_usb_mounted(void)
{
    return tud_mounted();
}

uint32_t tusb_time_millis_api(void)
{
    return g_systick_ms;
}

const uint8_t *tud_descriptor_device_cb(void)
{
    return (const uint8_t *)&device_desc;
}

const uint8_t *tud_descriptor_configuration_cb(uint8_t index)
{
    return (index == 0) ? config_desc : NULL;
}

const uint16_t *tud_descriptor_string_cb(uint8_t index, uint16_t langid)
{
    (void)langid;
    static uint16_t desc[32];
    static const char *const strings[] = {
        [STR_MANUFACTURER] = "X Hub",
        [STR_PRODUCT] = "X Hub Core",
        [STR_CONFIG] = "X Hub Config",
        [STR_VENDOR] = "X Hub Vendor",
    };
    size_t length = 0;

    if (index == STR_LANG) {
        desc[1] = 0x0409; /* en-US */
        length = 1;
    } else if (index == STR_SERIAL) {
        static const char hex[] = "0123456789ABCDEF";
        const uint32_t uid = *(const uint32_t *)0x1FFFF7E8u;
        for (size_t i = 0; i < 8; i++)
            desc[1 + i] = (uint16_t)hex[(uid >> (28 - 4 * i)) & 0x0F];
        length = 8;
    } else if (index < (sizeof(strings) / sizeof(strings[0])) && strings[index]) {
        const char *str = strings[index];
        while (str[length] && length < (sizeof(desc) / sizeof(desc[0]) - 1)) {
            desc[1 + length] = (uint16_t)str[length];
            length++;
        }
    } else {
        return NULL;
    }

    desc[0] = (uint16_t)((TUSB_DESC_STRING << 8) | (2 * length + 2));
    return desc;
}
