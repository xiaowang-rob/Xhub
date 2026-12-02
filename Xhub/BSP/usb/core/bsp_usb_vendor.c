/* Minimal TinyUSB Vendor byte-stream loopback for bring-up.
 *
 * Every chunk received on the Vendor OUT endpoint is written back on the IN
 * endpoint. Frame format, CRC and command dispatch come in a later stage. */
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

void tud_vendor_rx_cb(uint8_t index, const uint8_t *buffer, uint32_t size)
{
    (void)buffer;
    (void)size;

    if (index != 0 || !tud_vendor_mounted())
        return;

    for (;;) {
        uint8_t chunk[CFG_TUD_VENDOR_RX_EPSIZE];
        uint32_t count = tud_vendor_read(chunk, sizeof(chunk));
        if (count == 0)
            break;

        vendor_stats.rx_bytes += count;
        Protocol_Feed(PROTO_CH_USB, chunk, (uint16_t)count);
    }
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
