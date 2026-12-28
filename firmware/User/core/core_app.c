// ============================================================
// core_app.c — 原 Xhub-Core 主控功能的融合入口
//
// 与 DAPLink 共用 CH32V307：
//   - DAP 走 USBHS(PB6/PB7)，由 CherryUSB 驱动；
//   - 主控走 USBFS(PA11/PA12)，由 TinyUSB 驱动；
//   - 主控外设走 RS485(USART3) / CAN1(PB8/PB9)。
// 引脚映射见 board.h。
// ============================================================
#include "core_app.h"

#include "board.h"
#include "usb_monitor.h"
#include "bsp_usb.h"
#include "bsp_usb_vendor.h"
#include "can_bus.h"
#include "debug.h"
#include "protocol.h"
#include "rs485.h"

#define CORE_RS485_BAUD  115200u
#define CORE_CAN_BAUD    500000u
#define CORE_READ_CHUNK  192u
#define STATUS_PERIOD_MS 1000u
#define STATUS_PULSE_MS  100u
#define STATUS_SECOND_PULSE_MS 200u
#define STATUS_THIRD_PULSE_MS  400u

static bool usb_initialized;
static bool ext_power_fault_latched;
static bool led_override_active;
static bool led_override_on;
static uint32_t led_override_start;

void Core_IdentifyLed(bool on)
{
    led_override_start = bsp_usb_millis();
    led_override_on = on;
    led_override_active = true;
}

static void status_led_task(void)
{
    const uint32_t now = bsp_usb_millis();

    if (ext_power_fault_latched) {
        const uint32_t phase = now % STATUS_PERIOD_MS;
        const bool pulse = phase < STATUS_THIRD_PULSE_MS + STATUS_PULSE_MS &&
                           phase % STATUS_SECOND_PULSE_MS < STATUS_PULSE_MS;
        Board_Led_Set(pulse ? ENABLE : DISABLE);
        return;
    }

    if (!usb_initialized) {
        Board_Led_Set(ENABLE);
        return;
    }

    if (led_override_active && now - led_override_start < STATUS_PERIOD_MS) {
        Board_Led_Set(led_override_on ? ENABLE : DISABLE);
        return;
    }
    led_override_active = false;

    const uint32_t phase = now % STATUS_PERIOD_MS;
    const bool first_pulse = phase < STATUS_PULSE_MS;
    const bool second_pulse = !bsp_usb_mounted() && phase >= STATUS_SECOND_PULSE_MS &&
                              phase < STATUS_SECOND_PULSE_MS + STATUS_PULSE_MS;
    Board_Led_Set(first_pulse || second_pulse ? ENABLE : DISABLE);
}

void Core_Init(void)
{
    Board_Init();
    Board_Led_Set(ENABLE);
    RS485_Init(CORE_RS485_BAUD);
    CAN1_Init(CORE_CAN_BAUD);
    Protocol_Init();

    /* USB2514B RESET_N：电源稳定后保持低，再释放。
     * Hub 就绪后才能把主控挂到 Port2，所以这段必须排在 bsp_usb_init() 之前。 */
    Delay_Ms(XHUB_HUB_RESET_HOLD_MS);
    Board_Hub_ReleaseReset();
    Delay_Us(XHUB_HUB_STARTUP_US);

    usb_initialized = bsp_usb_init();

    ext_power_fault_latched = Board_ExtPower_HasFault();
    Board_ExtPower_Set(!ext_power_fault_latched);
}

// USB events: 0x90 = raw RS485 bytes, 0x91 = flags, ID LE32, DLC, data.
// Keep a pending event per bus on USB backpressure. Bound work for DAP.
static void forward_bus_data(void)
{
    static uint8_t serial[CORE_READ_CHUNK], can[14];
    static uint16_t serial_len, can_len;
    CanRxMsg msg;

    if (!can_len && CAN1_Receive(&msg)) {
        const bool ext = msg.IDE == CAN_Id_Extended;
        const bool remote = msg.RTR == CAN_RTR_Remote;
        const uint32_t id = ext ? msg.ExtId : msg.StdId;
        can[0] = (ext ? 1u : 0u) | (remote ? 2u : 0u);
        for (unsigned i = 0; i < 4; ++i)
            can[1+i] = (uint8_t)(id >> (8*i));
        can[5] = msg.DLC > 8 ? 8 : msg.DLC;
        can_len = 6;
        if (!remote)
            for (unsigned i = 0; i < can[5]; ++i)
                can[can_len++] = msg.Data[i];
    }
    if (can_len && bsp_usb_event_ready(can_len) && Protocol_Send(PROTO_CH_USB, 0x11u, can, can_len))
        can_len = 0;
    if (!serial_len)
        serial_len = RS485_Read(serial, sizeof(serial));
    if (serial_len && bsp_usb_event_ready(serial_len) && Protocol_Send(PROTO_CH_USB, 0x10u, serial, serial_len))
        serial_len = 0;
}

void Core_Process(void)
{
    if (!ext_power_fault_latched && Board_ExtPower_HasFault()) {
        Board_ExtPower_Set(false);
        ext_power_fault_latched = true;
    }

    if (usb_initialized)
        bsp_usb_task();
    status_led_task();
    CAN1_PeriodicPoll(usb_initialized && bsp_usb_ready());
    RS485_Task();
    CAN1_Task();

    if (usb_initialized && bsp_usb_mounted())
        forward_bus_data();
    if (usb_initialized) Monitor_Poll();
}
