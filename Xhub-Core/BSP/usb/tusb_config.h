#ifndef XHUB_TUSB_CONFIG_H
#define XHUB_TUSB_CONFIG_H

/* X Hub 主控: CH32F203RCT6, USBFS (PB6/PB7), full-speed device only. */
#define CFG_TUSB_MCU            OPT_MCU_CH32F20X
#define CFG_TUSB_OS             OPT_OS_NONE
#define CFG_TUSB_RHPORT0_MODE   (OPT_MODE_DEVICE | OPT_MODE_FULL_SPEED)

#define CFG_TUD_ENDPOINT0_SIZE  64

/* One Vendor interface used as the host<->MCU byte stream. */
#define CFG_TUD_VENDOR                  1
#define CFG_TUD_VENDOR_RX_EPSIZE        64
#define CFG_TUD_VENDOR_TX_EPSIZE        64
#define CFG_TUD_VENDOR_RX_BUFSIZE       256
#define CFG_TUD_VENDOR_TX_BUFSIZE       512

/* CH32F20x exposes two USB IPs; select USBFS, not USBHS/USBD. */
#define CFG_TUD_WCH_USBIP_USBFS         1
#define CFG_TUD_WCH_USBIP_USBHS         0

#endif
