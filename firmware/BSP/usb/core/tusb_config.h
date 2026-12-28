#ifndef XHUB_TUSB_CONFIG_H
#define XHUB_TUSB_CONFIG_H

/* X Hub 主控：CH32V307RCT6，USBFS（PA11/PA12）全速设备。
 *
 * 与 DAP 侧的 CherryUSB 分工：
 *   - CherryUSB 独占 USBHS（PB6/PB7，IRQn 85）→ Hub Port1，跑 CMSIS-DAP；
 *   - TinyUSB 独占 USBFS（PA11/PA12，IRQn 83）→ Hub Port2，跑主控 vendor 通道。
 * 两套栈各自单实例、各用独立中断向量，互不共享状态。
 */
#define CFG_TUSB_MCU            OPT_MCU_CH32V307
#define CFG_TUSB_OS             OPT_OS_NONE
#define CFG_TUSB_RHPORT0_MODE   (OPT_MODE_DEVICE | OPT_MODE_FULL_SPEED)

#define CFG_TUD_ENDPOINT0_SIZE  64

/* Interface 0 owns commands. Interface 1 is a separate, IN-only tap. */
#define CFG_TUD_VENDOR                  2
#define CFG_TUD_VENDOR_RX_EPSIZE        64
#define CFG_TUD_VENDOR_TX_EPSIZE        64
#define CFG_TUD_VENDOR_RX_BUFSIZE       256
#define CFG_TUD_VENDOR_TX_BUFSIZE       2048

/* CH32V307 同时有 USBFS 与 USBHS；本栈只驱动 USBFS，USBHS 留给 CherryUSB。 */
#define CFG_TUD_WCH_USBIP_USBFS         1
#define CFG_TUD_WCH_USBIP_USBHS         0

/* 不带主机栈，也不带调试日志，省 Flash。 */
#define CFG_TUH_ENABLED                 0

#endif
