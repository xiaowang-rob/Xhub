#include "bsp_usb.h"
#include "bsp_usb_vendor.h"

#include "ch32v30x.h"
#include "tusb.h"

/* TODO: replace with the production VID/PID before release. 0x1209/0x0001 is
 * the pid.codes test allocation, suitable only for bring-up. */
#define XHUB_USB_VID 0x1209u
#define XHUB_USB_PID 0x0001u

/* ---- 1 ms 时基 ------------------------------------------------------------
 * TinyUSB 在 OPT_OS_NONE 下要求应用提供 tusb_time_millis_api()。
 *
 * 不能用 SysTick：Debug/debug.c 的 Delay_Us()/Delay_Ms() 在轮询 SysTick->SR
 * 的 CMP 位做忙等，抢同一个比较器，一旦开成 1 ms 中断两边都会错。
 * 因此改用 TIM2 的更新中断。
 *
 * 时钟：HCLK = 144 MHz，APB1 = HCLK/2 = 72 MHz，定时器时钟在 APB 预分频
 * 不为 1 时是 PCLK1 × 2 = 144 MHz。
 *   PSC = 144 - 1    -> 1 MHz 计数
 *   ARR = 1000 - 1  -> 1 ms 溢出
 * ------------------------------------------------------------------------- */
#define XHUB_TIMEBASE_HZ 1000000u

static volatile uint32_t g_time_ms;

uint32_t bsp_usb_millis(void)
{
    return g_time_ms;
}

uint32_t tusb_time_millis_api(void)
{
    return bsp_usb_millis();
}

void TIM2_IRQHandler(void) __attribute__((interrupt("WCH-Interrupt-fast")));
void TIM2_IRQHandler(void)
{
    if (TIM_GetITStatus(TIM2, TIM_IT_Update) != RESET) {
        TIM_ClearITPendingBit(TIM2, TIM_IT_Update);
        g_time_ms++;
    }
}

static void timebase_init(void)
{
    RCC_ClocksTypeDef clocks;
    TIM_TimeBaseInitTypeDef tb = {0};
    uint32_t tim_clk;
    uint32_t psc;

    RCC_GetClocksFreq(&clocks);
    /* APB 预分频为 1 时定时器时钟等于 PCLK1，否则是 PCLK1 的 2 倍。 */
    tim_clk = (clocks.HCLK_Frequency == clocks.PCLK1_Frequency)
                  ? clocks.PCLK1_Frequency
                  : clocks.PCLK1_Frequency * 2u;
    psc = tim_clk / XHUB_TIMEBASE_HZ - 1u;

    RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM2, ENABLE);

    tb.TIM_Prescaler = (uint16_t)psc;
    tb.TIM_Period = XHUB_TIMEBASE_HZ / 1000u - 1u; /* 1 ms */
    tb.TIM_ClockDivision = TIM_CKD_DIV1;
    tb.TIM_CounterMode = TIM_CounterMode_Up;
    TIM_TimeBaseInit(TIM2, &tb);

    /* 先清掉初始化时产生的更新标志，再开中断，否则第一拍会丢一次计数。 */
    TIM_ClearITPendingBit(TIM2, TIM_IT_Update);
    TIM_ITConfig(TIM2, TIM_IT_Update, ENABLE);
    TIM_Cmd(TIM2, ENABLE);

    NVIC_EnableIRQ(TIM2_IRQn);
}

/* ---- USBFS（PA11/PA12）---------------------------------------------------
 * 与 DAP 侧的 CherryUSB 分工：CherryUSB 独占 USBHS（PB6/PB7），
 * 本文件驱动 USBFS（PA11/PA12），两套栈各用独立中断向量。
 * ------------------------------------------------------------------------- */
static void usbfs_clock_init(void)
{
    /* USBFS 需要 48 MHz：PLL 144 MHz / 3。 */
    RCC_USBFSCLKConfig(RCC_USBFSCLKSource_PLLCLK_Div3);
    RCC_AHBPeriphClockCmd(RCC_AHBPeriph_USBFS, ENABLE);
}

static void usbfs_gpio_init(void)
{
    GPIO_InitTypeDef gpio = {0};

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);

    /* PA11 = USBFS_DM，PA12 = USBFS_DP。芯片内置终端，引脚按浮空输入配置。 */
    gpio.GPIO_Pin = GPIO_Pin_11 | GPIO_Pin_12;
    gpio.GPIO_Mode = GPIO_Mode_IN_FLOATING;
    gpio.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(GPIOA, &gpio);
}

/* ---- 描述符 --------------------------------------------------------------- */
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
    .bcdUSB = 0x0210,
    .bDeviceClass = 0, // Class per interface for usbccgp.
    .bDeviceSubClass = 0,
    .bDeviceProtocol = 0,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = XHUB_USB_VID,
    .idProduct = XHUB_USB_PID,
#ifdef XHUB_HW_V12
    .bcdDevice = 0x0122,
#else
    .bcdDevice = 0x010e,
#endif
    .iManufacturer = STR_MANUFACTURER,
    .iProduct = STR_PRODUCT,
    .iSerialNumber = STR_SERIAL,
    .bNumConfigurations = 1,
};

static const uint8_t config_desc[] = {
    TUD_CONFIG_DESCRIPTOR(1, 2, STR_CONFIG,
                          TUD_CONFIG_DESC_LEN + TUD_VENDOR_DESC_LEN + 16,
                          TUSB_DESC_CONFIG_ATT_SELF_POWERED, 100),
    TUD_VENDOR_DESCRIPTOR(0, STR_VENDOR, 0x01, 0x81, 64),
    9, TUSB_DESC_INTERFACE, 1, 0, 1, TUSB_CLASS_VENDOR_SPECIFIC, 0, 0, 0,
    7, TUSB_DESC_ENDPOINT, 0x82, TUSB_XFER_BULK, 64, 0, 0,
};

bool bsp_usb_init(void)
{
    const tusb_rhport_init_t init = {
        .role = TUSB_ROLE_DEVICE,
        .speed = TUSB_SPEED_FULL,
    };

    timebase_init();
    usbfs_clock_init();
    usbfs_gpio_init();

    return tusb_init(0, &init);
}

void bsp_usb_task(void)
{
    tud_task_ext(0, false);
    bsp_usb_vendor_poll();
}

void USBFS_IRQHandler(void) __attribute__((interrupt("WCH-Interrupt-fast")));
void USBFS_IRQHandler(void)
{
    tusb_int_handler(0, true);
}

bool bsp_usb_ready(void) { return tud_ready(); }

bool bsp_usb_mounted(void)
{
    return tud_mounted();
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
        [STR_MANUFACTURER] = "XHub",
        [STR_PRODUCT] = "XHub-Core",
        [STR_CONFIG] = "XHub Config",
        [STR_VENDOR] = "XHub Vendor",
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

// MS OS 2.0: header + one configuration subset + two WINUSB function subsets.
// The first interface retains the control GUID. The second has its own GUID.
static const uint8_t xhub_ms_os[] = {
    10,0, 0,0, 0,0,3,6, 0x52,1,
    8,0, 1,0, 0,0, 0x48,1,
    8,0, 2,0, 0,0, 0xa0,0,
    0x14, 0x00, 0x03, 0x00, 0x57, 0x49, 0x4e, 0x55, 0x53, 0x42, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x84, 0x00, 0x04, 0x00,
    0x07, 0x00, 0x2a, 0x00, 0x44, 0x00, 0x65, 0x00, 0x76, 0x00, 0x69, 0x00,
    0x63, 0x00, 0x65, 0x00, 0x49, 0x00, 0x6e, 0x00, 0x74, 0x00, 0x65, 0x00,
    0x72, 0x00, 0x66, 0x00, 0x61, 0x00, 0x63, 0x00, 0x65, 0x00, 0x47, 0x00,
    0x55, 0x00, 0x49, 0x00, 0x44, 0x00, 0x73, 0x00, 0x00, 0x00, 0x50, 0x00,
    0x7b, 0x00, 0x41, 0x00, 0x45, 0x00, 0x30, 0x00, 0x33, 0x00, 0x38, 0x00,
    0x36, 0x00, 0x36, 0x00, 0x39, 0x00, 0x2d, 0x00, 0x45, 0x00, 0x34, 0x00,
    0x39, 0x00, 0x31, 0x00, 0x2d, 0x00, 0x34, 0x00, 0x41, 0x00, 0x30, 0x00,
    0x31, 0x00, 0x2d, 0x00, 0x42, 0x00, 0x31, 0x00, 0x46, 0x00, 0x42, 0x00,
    0x2d, 0x00, 0x32, 0x00, 0x30, 0x00, 0x37, 0x00, 0x41, 0x00, 0x44, 0x00,
    0x34, 0x00, 0x37, 0x00, 0x41, 0x00, 0x33, 0x00, 0x46, 0x00, 0x39, 0x00,
    0x30, 0x00, 0x7d, 0x00, 0x00, 0x00, 0x00, 0x00,
    8,0, 2,0, 1,0, 0xa0,0,
    0x14, 0x00, 0x03, 0x00, 0x57, 0x49, 0x4e, 0x55, 0x53, 0x42, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x84, 0x00, 0x04, 0x00,
    0x07, 0x00, 0x2a, 0x00, 0x44, 0x00, 0x65, 0x00, 0x76, 0x00, 0x69, 0x00,
    0x63, 0x00, 0x65, 0x00, 0x49, 0x00, 0x6e, 0x00, 0x74, 0x00, 0x65, 0x00,
    0x72, 0x00, 0x66, 0x00, 0x61, 0x00, 0x63, 0x00, 0x65, 0x00, 0x47, 0x00,
    0x55, 0x00, 0x49, 0x00, 0x44, 0x00, 0x73, 0x00, 0x00, 0x00, 0x50, 0x00,
    0x7b, 0x00, 0x41, 0x00, 0x45, 0x00, 0x30, 0x00, 0x33, 0x00, 0x38, 0x00,
    0x36, 0x00, 0x36, 0x00, 0x39, 0x00, 0x2d, 0x00, 0x45, 0x00, 0x34, 0x00,
    0x39, 0x00, 0x31, 0x00, 0x2d, 0x00, 0x34, 0x00, 0x41, 0x00, 0x30, 0x00,
    0x31, 0x00, 0x2d, 0x00, 0x42, 0x00, 0x31, 0x00, 0x46, 0x00, 0x42, 0x00,
    0x2d, 0x00, 0x32, 0x00, 0x30, 0x00, 0x37, 0x00, 0x41, 0x00, 0x44, 0x00,
    0x34, 0x00, 0x37, 0x00, 0x41, 0x00, 0x33, 0x00, 0x46, 0x00, 0x39, 0x00,
    0x31, 0x00, 0x7d, 0x00, 0x00, 0x00, 0x00, 0x00,
};
_Static_assert(sizeof(xhub_ms_os)==338, "Invalid function subset length");
static const uint8_t xhub_bos[] = {
    TUD_BOS_DESCRIPTOR(TUD_BOS_DESC_LEN + TUD_BOS_MICROSOFT_OS_DESC_LEN, 1),
    TUD_BOS_MS_OS_20_DESCRIPTOR(sizeof(xhub_ms_os), 0x21)
};

const uint8_t *tud_descriptor_bos_cb(void) { return xhub_bos; }

bool tud_vendor_control_xfer_cb(uint8_t rhport, uint8_t stage,
                                tusb_control_request_t const *req)
{
    if (req->bmRequestType != 0xc0 || req->bRequest != 0x21 ||
        req->wIndex != 7 || req->wValue != 0)
        return false;
    if (stage != CONTROL_STAGE_SETUP)
        return true;
    return tud_control_xfer(rhport, req, (void *)xhub_ms_os, sizeof(xhub_ms_os));
}
