#ifndef XHUB_BSP_USB_H
#define XHUB_BSP_USB_H

#include <stdbool.h>
#include <stdint.h>

/* 启动 TinyUSB 设备栈，走 USBFS（PA11/PA12）。
 * 会顺带初始化 TIM2 的 1 ms 时基（TinyUSB 的 tusb_time_millis_api 依赖它）。 */
bool bsp_usb_init(void);

/* 在主循环里驱动 TinyUSB 设备任务。 */
void bsp_usb_task(void);

/* 中断入口由 BSP/usb/core/bsp_usb.c 里的 USBFS_IRQHandler 直接提供，
 * 不需要在 ch32v30x_it.c 里再转一层。 */

/* 主机完成配置后返回 true。 */
bool bsp_usb_ready(void);
bool bsp_usb_mounted(void);

/* TIM2 monotonic millisecond counter, active after bsp_usb_init(). */
uint32_t bsp_usb_millis(void);

#endif
