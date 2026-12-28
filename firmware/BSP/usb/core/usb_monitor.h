#pragma once
#include <stdint.h>
void Monitor_Poll(void);
void Monitor_Queued(uint8_t cmd, const uint8_t *data, uint16_t len);
void Monitor_Received(const uint8_t *frame, uint16_t len);
