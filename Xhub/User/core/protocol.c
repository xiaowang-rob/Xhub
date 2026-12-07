// ============================================================
// protocol.c — 统一帧协议与命令分发
//
// USB/RS485 使用带 CRC 的完整帧；CAN 使用 8 字节短帧。
// 命令处理集中在 protocol_dispatch()，通道只负责收发字节。
// ============================================================
#include "protocol.h"

#include <stddef.h>
#include <string.h>

#include "board.h"
#include "bsp_usb_vendor.h"
#include "can_bus.h"
#include "core_app.h"
#include "debug.h"
#include "rs485.h"

// ---------- 本板配置 ----------
#define PROTO_HEADER_LEN 5u
#define PROTO_CRC_LEN 2u
#define PROTO_MAX_FRAME (PROTO_HEADER_LEN + PROTO_MAX_PAYLOAD + PROTO_CRC_LEN)

enum {
    CMD_PING = 0x01,
    CMD_GET_STATUS = 0x02,
    CMD_SET_LED = 0x03,
    CMD_HUB_RESET = 0x04,
    CMD_RS485_TX = 0x05,
    CMD_CAN_TX = 0x06,
    CMD_GET_STATS = 0x07
};

// ---------- 实例 ----------
typedef struct {
    uint8_t buf[PROTO_MAX_FRAME];
    uint16_t len;
    uint16_t expected; // 0 = 尚未读到长度字段
} tParser;

static struct {
    tParser parser[2]; // USB / RS485
    uint32_t can_reply_id; // 最近一次 CAN 请求的 ID，用于同 ID 回复
    tProtoStats stats;
} proto;

// ---------- CRC ----------
uint16_t Protocol_Crc16(const uint8_t *data, uint16_t len) {
    uint16_t crc = 0xFFFFu;

    for (uint16_t i = 0u; i < len; ++i) {
        crc ^= (uint16_t)data[i] << 8;
        for (uint8_t bit = 0u; bit < 8u; ++bit) {
            crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u)
                                  : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

// ---------- 发送 ----------
bool Protocol_Send(tProtoChannel ch, uint8_t cmd, const uint8_t *payload,
                   uint16_t len) {
    uint8_t frame[PROTO_MAX_FRAME];
    uint16_t total;

    if (len > PROTO_MAX_PAYLOAD || (len > 0u && payload == NULL))
        return false;

    frame[0] = PROTO_SOF0;
    frame[1] = PROTO_SOF1;
    frame[2] = (uint8_t)(cmd | PROTO_REPLY_FLAG);
    frame[3] = (uint8_t)(len & 0xFFu);
    frame[4] = (uint8_t)(len >> 8);
    if (len > 0u)
        memcpy(&frame[PROTO_HEADER_LEN], payload, len);

    total = (uint16_t)(PROTO_HEADER_LEN + len);
    uint16_t crc = Protocol_Crc16(&frame[2], (uint16_t)(3u + len));
    frame[total++] = (uint8_t)(crc & 0xFFu);
    frame[total++] = (uint8_t)(crc >> 8);

    bool ok = false;
    if (ch == PROTO_CH_USB) {
        ok = bsp_usb_vendor_send(frame, total);
    } else if (ch == PROTO_CH_RS485) {
        ok = RS485_Send(frame, total);
    } else if (ch == PROTO_CH_CAN) {
        // CAN 短帧：cmd | 0x80 + payload，最多 7 字节，同请求 ID 回复。
        uint8_t can_frame[8];
        if (len > 7u) {
            proto.stats.tx_dropped++;
            return false;
        }
        can_frame[0] = (uint8_t)(cmd | PROTO_REPLY_FLAG);
        if (len > 0u)
            memcpy(&can_frame[1], payload, len);
        ok = CAN1_Send(proto.can_reply_id, false, can_frame, (uint8_t)(1u + len));
    }

    if (ok)
        proto.stats.tx_frames++;
    else
        proto.stats.tx_dropped++;
    return ok;
}

// ---------- 命令处理 ----------
static void protocol_dispatch(tProtoChannel ch, uint8_t cmd,
                              const uint8_t *payload, uint16_t len) {
    uint8_t reply[32];

    switch (cmd & (uint8_t)~PROTO_REPLY_FLAG) {
    case CMD_PING:
        (void)Protocol_Send(ch, CMD_PING, payload, len);
        break;

    case CMD_SET_LED:
        if (len >= 1u) {
            Core_IdentifyLed(payload[0] != 0u);
            reply[0] = payload[0];
            (void)Protocol_Send(ch, CMD_SET_LED, reply, 1u);
        }
        break;

    case CMD_HUB_RESET:
        Board_Hub_AssertReset();
        Delay_Ms(XHUB_HUB_RESET_HOLD_MS);
        Board_Hub_ReleaseReset();
        Delay_Us(XHUB_HUB_STARTUP_US);
        (void)Protocol_Send(ch, CMD_HUB_RESET, NULL, 0u);
        break;

    case CMD_RS485_TX:
        if (len > 0u) {
            bool ok = RS485_Send(payload, len);
            reply[0] = ok ? 1u : 0u;
            (void)Protocol_Send(ch, CMD_RS485_TX, reply, 1u);
        }
        break;

    case CMD_CAN_TX:
        if (len >= 3u) {
            uint32_t id = (uint32_t)payload[0] | ((uint32_t)payload[1] << 8);
            uint8_t can_len = payload[2];
            bool ok = (can_len <= 8u && (uint16_t)(3u + can_len) <= len) &&
                      CAN1_Send(id, false, &payload[3], can_len);
            reply[0] = ok ? 1u : 0u;
            (void)Protocol_Send(ch, CMD_CAN_TX, reply, 1u);
        }
        break;

    case CMD_GET_STATUS: {
        uint16_t n = 0u;
        reply[n++] = 0x01u; // 协议版本
        reply[n++] = (uint8_t)(Board_Led_Get() ? 1u : 0u);
        (void)Protocol_Send(ch, CMD_GET_STATUS, reply, n);
        break;
    }

    case CMD_GET_STATS: {
        const tProtoStats *ps = &proto.stats;
        const tRs485Stats *rs = RS485_Stats();
        const tCanStats *cs = CAN1_Stats();
        uint16_t n = 0u;

        // CAN 短帧只能带 7 字节：只回 TEC/REC/Bus-Off 计数低字节。
        if (ch == PROTO_CH_CAN) {
            reply[0] = cs->tec;
            reply[1] = cs->rec;
            reply[2] = (uint8_t)(cs->bus_off & 0xFFu);
            (void)Protocol_Send(ch, CMD_GET_STATS, reply, 3u);
            break;
        }

        // 协议统计（24 字节）
        memcpy(&reply[n], &ps->rx_frames, 4); n += 4;
        memcpy(&reply[n], &ps->crc_errors, 4); n += 4;
        memcpy(&reply[n], &ps->unknown_cmds, 4); n += 4;
        reply[n++] = rs->tx_dropped > 0u ? 1u : 0u;
        reply[n++] = cs->tec;
        reply[n++] = cs->rec;
        (void)Protocol_Send(ch, CMD_GET_STATS, reply, n);
        break;
    }

    default:
        proto.stats.unknown_cmds++;
        break;
    }
}

// ---------- 接收解析 ----------
static void parser_reset(tParser *p) {
    p->len = 0u;
    p->expected = 0u;
}

static void parser_feed(tProtoChannel ch, tParser *p, const uint8_t *data,
                        uint16_t len) {
    for (uint16_t i = 0u; i < len; ++i) {
        uint8_t b = data[i];

        if (p->len == 0u && b != PROTO_SOF0)
            continue;

        if (p->len >= PROTO_MAX_FRAME) {
            parser_reset(p);
            continue;
        }

        p->buf[p->len++] = b;

        if (p->len == 2u &&
            !(p->buf[0] == PROTO_SOF0 && p->buf[1] == PROTO_SOF1)) {
            parser_reset(p);
            continue;
        }

        if (p->len == PROTO_HEADER_LEN) {
            uint16_t plen = (uint16_t)p->buf[3] | ((uint16_t)p->buf[4] << 8);
            if (plen > PROTO_MAX_PAYLOAD) {
                proto.stats.length_errors++;
                parser_reset(p);
                continue;
            }
            p->expected = (uint16_t)(PROTO_HEADER_LEN + plen + PROTO_CRC_LEN);
        }

        if (p->expected != 0u && p->len == p->expected) {
            uint16_t plen = p->expected - PROTO_HEADER_LEN - PROTO_CRC_LEN;
            uint16_t rx_crc = (uint16_t)p->buf[p->expected - 2u] |
                              ((uint16_t)p->buf[p->expected - 1u] << 8);
            uint16_t calc = Protocol_Crc16(&p->buf[2], (uint16_t)(3u + plen));

            if (rx_crc != calc) {
                proto.stats.crc_errors++;
            } else {
                proto.stats.rx_frames++;
                protocol_dispatch(ch, p->buf[2], &p->buf[PROTO_HEADER_LEN],
                                  plen);
            }
            parser_reset(p);
        }
    }
}

// ---------- 对外接口 ----------
void Protocol_Init(void) {
    memset(&proto, 0, sizeof(proto));
    proto.can_reply_id = 0x7FFu;
}

void Protocol_Feed(tProtoChannel ch, const uint8_t *data, uint16_t len) {
    if (data == NULL || len == 0u)
        return;
    if (ch == PROTO_CH_USB)
        parser_feed(ch, &proto.parser[0], data, len);
    else if (ch == PROTO_CH_RS485)
        parser_feed(ch, &proto.parser[1], data, len);
}

void Protocol_HandleCan(uint32_t id, const uint8_t *data, uint8_t len) {
    if (data == NULL || len == 0u)
        return;
    proto.can_reply_id = id & 0x7FFu;
    proto.stats.rx_frames++;
    protocol_dispatch(PROTO_CH_CAN, data[0], &data[1],
                      (uint16_t)(len - 1u));
}

const tProtoStats *Protocol_Stats(void) {
    return &proto.stats;
}
