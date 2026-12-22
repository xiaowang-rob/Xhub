#include "bsp_usb_vendor.h"

#include "protocol.h"
#include "tusb.h"

static bsp_usb_vendor_stats_t vendor_stats;

void bsp_usb_vendor_reset(void)
{
    vendor_stats.rx_bytes = 0;
    vendor_stats.tx_bytes = 0;
}

const bsp_usb_vendor_stats_t *bsp_usb_vendor_stats(void)
{
    return &vendor_stats;
}

// A 64-byte read can finish one partial PING (263 bytes back) followed
// by up to nine complete requests. Each extra request expands by at most
// 24 bytes (CAN_QUEUE: 7 -> 31). The PING itself expands by zero.
#define USB_READ_SIZE 64u
#define USB_MIN_FRAME 7u
#define USB_REPLY_RESERVE (PROTO_MAX_PAYLOAD + USB_MIN_FRAME + USB_READ_SIZE - 1u + \
                           ((USB_READ_SIZE - 1u) / USB_MIN_FRAME) * 24u)
_Static_assert(CFG_TUD_VENDOR_TX_BUFSIZE >= USB_REPLY_RESERVE, "TX FIFO too small");

// Keep enough FIFO space to dispatch another OUT packet even under continuous RX.
bool bsp_usb_event_ready(uint16_t payload) {
    return tud_ready() && tud_vendor_mounted() &&
        tud_vendor_write_available() >= USB_REPLY_RESERVE + USB_MIN_FRAME + payload;
}

void bsp_usb_vendor_poll(void)
{
    if (!tud_ready() || !tud_vendor_mounted() || !tud_vendor_available())
        return;
    // Leave OUT data inside TinyUSB when IN is full. TinyUSB stops rearming
    // OUT automatically. Poll again after task dispatch even without new OUT.
    if (tud_vendor_write_available() < USB_REPLY_RESERVE)
        return;
    uint8_t chunk[USB_READ_SIZE];
    uint32_t count = tud_vendor_read(chunk, sizeof(chunk));
    if (count != 0) {
        vendor_stats.rx_bytes += count;
        Protocol_Feed(PROTO_CH_USB, chunk, (uint16_t)count);
    }
}

void tud_vendor_rx_cb(uint8_t index, const uint8_t *buffer, uint32_t size)
{
    (void)buffer;
    (void)size;
    if (index == 0)
        bsp_usb_vendor_poll();
}

bool bsp_usb_vendor_send(const uint8_t *data, uint16_t len) {
    if (data == NULL || len == 0U)
        return false;
    if (!tud_ready() || !tud_vendor_mounted())
        return false;
    if (tud_vendor_write_available() < len)
        return false;

    uint32_t written = tud_vendor_write(data, len);
    tud_vendor_write_flush();
    vendor_stats.tx_bytes += written;
    return written == len;
}
