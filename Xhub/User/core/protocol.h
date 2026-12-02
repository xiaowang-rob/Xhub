#ifndef XHUB_PROTOCOL_H
#define XHUB_PROTOCOL_H

#include <stdbool.h>
#include <stdint.h>

// 统一帧协议（USB Vendor / RS485）
//
// | 0xA5 | 0x5A | cmd | len_lo | len_hi | payload[0..len-1] | crc16_lo | crc16_hi |
// CRC16-CCITT（0x1021，初值 0xFFFF）覆盖 cmd 到 payload。
// CAN 只有 8 字节，使用短帧：data[0]=cmd，data[1..] 为 payload，无软件 CRC。

#define PROTO_SOF0 0xA5u
#define PROTO_SOF1 0x5Au
#define PROTO_MAX_PAYLOAD 256u
#define PROTO_REPLY_FLAG 0x80u

typedef enum {
    PROTO_CH_USB = 0,
    PROTO_CH_RS485,
    PROTO_CH_CAN,
    PROTO_CH_COUNT
} tProtoChannel;

typedef struct {
    uint32_t rx_frames;
    uint32_t tx_frames;
    uint32_t crc_errors;
    uint32_t length_errors;
    uint32_t unknown_cmds;
    uint32_t tx_dropped;
} tProtoStats;

void Protocol_Init(void);

// 流式喂入字节（USB/RS485）；内部按通道维护解析状态。
void Protocol_Feed(tProtoChannel ch, const uint8_t *data, uint16_t len);

// CAN 短帧入口。
void Protocol_HandleCan(uint32_t id, const uint8_t *data, uint8_t len);

// 组帧并发送到指定通道；命令自动带回复标志。
bool Protocol_Send(tProtoChannel ch, uint8_t cmd, const uint8_t *payload,
                   uint16_t len);

const tProtoStats *Protocol_Stats(void);

uint16_t Protocol_Crc16(const uint8_t *data, uint16_t len);

#endif
