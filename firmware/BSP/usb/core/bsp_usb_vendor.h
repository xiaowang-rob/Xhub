#ifndef XHUB_BSP_USB_VENDOR_H
#define XHUB_BSP_USB_VENDOR_H

#include <stdbool.h>
#include <stdint.h>

bool bsp_usb_event_ready(uint16_t payload);
void bsp_usb_vendor_poll(void);
typedef struct {
    uint32_t rx_bytes;
    uint32_t tx_bytes;
} bsp_usb_vendor_stats_t;

const bsp_usb_vendor_stats_t *bsp_usb_vendor_stats(void);

// 通过 Vendor IN 端点发送一帧（非阻塞；缓冲不足时返回 false）。
bool bsp_usb_vendor_send(const uint8_t *data, uint16_t len);
void bsp_usb_vendor_reset(void);

#endif
