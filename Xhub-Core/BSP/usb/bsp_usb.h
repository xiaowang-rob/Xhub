#ifndef XHUB_BSP_USB_H
#define XHUB_BSP_USB_H

#include <stdbool.h>
#include <stdint.h>

/* Start the TinyUSB device stack on USBFS (PB6/PB7). Call after the hub has
 * been released from reset. */
bool bsp_usb_init(void);

/* Run the TinyUSB device task from the main loop. */
void bsp_usb_task(void);

/* USBFS interrupt entry, called from USBFS_IRQHandler. */
void BSP_USB_IRQHandler(void);

/* True once the host has configured the device. */
bool bsp_usb_mounted(void);

#endif
