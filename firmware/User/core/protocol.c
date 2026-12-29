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
#include "usb_monitor.h"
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
    CMD_GET_STATS = 0x07,
    CMD_CAN_TEST = 0x08,
    CMD_RS485_STATS = 0x09,
    CMD_BUS_CONFIG = 0x0a,
    CMD_CAN_QUEUE = 0x0b,
    CMD_CAN_RX_STATS = 0x0c,
    CMD_TYPEC_STATUS = 0x0f,
    CMD_CAN_FRAME = 0x12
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
// CRC-16/CCITT-FALSE: polynomial 0x1021, initial value 0xFFFF, MSB first.
static const uint16_t crc16_table[256] = {
    0x0000u, 0x1021u, 0x2042u, 0x3063u, 0x4084u, 0x50A5u, 0x60C6u, 0x70E7u,
    0x8108u, 0x9129u, 0xA14Au, 0xB16Bu, 0xC18Cu, 0xD1ADu, 0xE1CEu, 0xF1EFu,
    0x1231u, 0x0210u, 0x3273u, 0x2252u, 0x52B5u, 0x4294u, 0x72F7u, 0x62D6u,
    0x9339u, 0x8318u, 0xB37Bu, 0xA35Au, 0xD3BDu, 0xC39Cu, 0xF3FFu, 0xE3DEu,
    0x2462u, 0x3443u, 0x0420u, 0x1401u, 0x64E6u, 0x74C7u, 0x44A4u, 0x5485u,
    0xA56Au, 0xB54Bu, 0x8528u, 0x9509u, 0xE5EEu, 0xF5CFu, 0xC5ACu, 0xD58Du,
    0x3653u, 0x2672u, 0x1611u, 0x0630u, 0x76D7u, 0x66F6u, 0x5695u, 0x46B4u,
    0xB75Bu, 0xA77Au, 0x9719u, 0x8738u, 0xF7DFu, 0xE7FEu, 0xD79Du, 0xC7BCu,
    0x48C4u, 0x58E5u, 0x6886u, 0x78A7u, 0x0840u, 0x1861u, 0x2802u, 0x3823u,
    0xC9CCu, 0xD9EDu, 0xE98Eu, 0xF9AFu, 0x8948u, 0x9969u, 0xA90Au, 0xB92Bu,
    0x5AF5u, 0x4AD4u, 0x7AB7u, 0x6A96u, 0x1A71u, 0x0A50u, 0x3A33u, 0x2A12u,
    0xDBFDu, 0xCBDCu, 0xFBBFu, 0xEB9Eu, 0x9B79u, 0x8B58u, 0xBB3Bu, 0xAB1Au,
    0x6CA6u, 0x7C87u, 0x4CE4u, 0x5CC5u, 0x2C22u, 0x3C03u, 0x0C60u, 0x1C41u,
    0xEDAEu, 0xFD8Fu, 0xCDECu, 0xDDCDu, 0xAD2Au, 0xBD0Bu, 0x8D68u, 0x9D49u,
    0x7E97u, 0x6EB6u, 0x5ED5u, 0x4EF4u, 0x3E13u, 0x2E32u, 0x1E51u, 0x0E70u,
    0xFF9Fu, 0xEFBEu, 0xDFDDu, 0xCFFCu, 0xBF1Bu, 0xAF3Au, 0x9F59u, 0x8F78u,
    0x9188u, 0x81A9u, 0xB1CAu, 0xA1EBu, 0xD10Cu, 0xC12Du, 0xF14Eu, 0xE16Fu,
    0x1080u, 0x00A1u, 0x30C2u, 0x20E3u, 0x5004u, 0x4025u, 0x7046u, 0x6067u,
    0x83B9u, 0x9398u, 0xA3FBu, 0xB3DAu, 0xC33Du, 0xD31Cu, 0xE37Fu, 0xF35Eu,
    0x02B1u, 0x1290u, 0x22F3u, 0x32D2u, 0x4235u, 0x5214u, 0x6277u, 0x7256u,
    0xB5EAu, 0xA5CBu, 0x95A8u, 0x8589u, 0xF56Eu, 0xE54Fu, 0xD52Cu, 0xC50Du,
    0x34E2u, 0x24C3u, 0x14A0u, 0x0481u, 0x7466u, 0x6447u, 0x5424u, 0x4405u,
    0xA7DBu, 0xB7FAu, 0x8799u, 0x97B8u, 0xE75Fu, 0xF77Eu, 0xC71Du, 0xD73Cu,
    0x26D3u, 0x36F2u, 0x0691u, 0x16B0u, 0x6657u, 0x7676u, 0x4615u, 0x5634u,
    0xD94Cu, 0xC96Du, 0xF90Eu, 0xE92Fu, 0x99C8u, 0x89E9u, 0xB98Au, 0xA9ABu,
    0x5844u, 0x4865u, 0x7806u, 0x6827u, 0x18C0u, 0x08E1u, 0x3882u, 0x28A3u,
    0xCB7Du, 0xDB5Cu, 0xEB3Fu, 0xFB1Eu, 0x8BF9u, 0x9BD8u, 0xABBBu, 0xBB9Au,
    0x4A75u, 0x5A54u, 0x6A37u, 0x7A16u, 0x0AF1u, 0x1AD0u, 0x2AB3u, 0x3A92u,
    0xFD2Eu, 0xED0Fu, 0xDD6Cu, 0xCD4Du, 0xBDAAu, 0xAD8Bu, 0x9DE8u, 0x8DC9u,
    0x7C26u, 0x6C07u, 0x5C64u, 0x4C45u, 0x3CA2u, 0x2C83u, 0x1CE0u, 0x0CC1u,
    0xEF1Fu, 0xFF3Eu, 0xCF5Du, 0xDF7Cu, 0xAF9Bu, 0xBFBAu, 0x8FD9u, 0x9FF8u,
    0x6E17u, 0x7E36u, 0x4E55u, 0x5E74u, 0x2E93u, 0x3EB2u, 0x0ED1u, 0x1EF0u,
};

uint16_t Protocol_Crc16(const uint8_t *data, uint16_t len) {
    uint16_t crc = 0xFFFFu;
    for (uint16_t i = 0u; i < len; ++i) {
        uint8_t index = (uint8_t)((crc >> 8) ^ data[i]);
        crc = (uint16_t)((crc << 8) ^ crc16_table[index]);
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
        if (ok && (cmd==0x10u || cmd==0x11u)) Monitor_Received(frame,total);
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

    // Commands are accepted only from USB, never from replies or bus traffic.
    if (ch != PROTO_CH_USB || (cmd & PROTO_REPLY_FLAG))
        return;
    switch (cmd) {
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
            if (ok) Monitor_Queued(0x95,payload,len);
        }
        break;

    case CMD_CAN_FRAME:
        // Same admission ACK as legacy TX. Tap payload matches CAN RX (0x91).
        reply[0] = CAN1_SendWire(payload, len) ? 1u : 0u;
        (void)Protocol_Send(ch, CMD_CAN_TX, reply, 1u);
        if (reply[0]) Monitor_Queued(0x97, payload, len);
        break;

    case CMD_CAN_TX: {
        bool ok = len >= 3u && payload[2] <= 8u && len == 3u + payload[2] &&
                  CAN1_Send(payload[0] | ((uint32_t)payload[1] << 8), false, payload+3, payload[2]);
        reply[0] = ok ? 1u : 0u;
        (void)Protocol_Send(ch, CMD_CAN_TX, reply, 1u);
        if (ok) Monitor_Queued(0x96, payload, len);
        break;
    }

    case CMD_CAN_RX_STATS: {
        CanRxStats snapshot;
        _Static_assert(sizeof(snapshot)==20, "CAN RX wire format");
        CAN1_RxStats(&snapshot);
        (void)Protocol_Send(ch,cmd,(const uint8_t *)&snapshot,sizeof(snapshot));
        break;
    }

    case CMD_CAN_QUEUE: {
        CanQueueStats snapshot;
        _Static_assert(sizeof(snapshot)==24, "CAN queue wire format");
        CAN1_QueueStats(&snapshot);
        (void)Protocol_Send(ch,cmd,(const uint8_t *)&snapshot,sizeof(snapshot));
        break;
    }

    case CMD_BUS_CONFIG: {
        // Empty query or [bus, rate LE32, format]. Always return both rates.
        uint8_t status = len == 0 ? 0 : 1;
        if (len == 6) {
            uint32_t rate;
            memcpy(&rate, payload + 1, 4);
            if (payload[0] == 1 && !payload[5]) status = CAN1_SetBaud(rate);
            if (payload[0] == 2) status = RS485_Configure(rate, payload[5]);
        }
        uint32_t can_rate = CAN1_Baud(), serial_rate = RS485_Baud();
        reply[0] = status;
        memcpy(reply + 1, &can_rate, 4);
        memcpy(reply + 5, &serial_rate, 4);
        reply[9] = RS485_Format();
        (void)Protocol_Send(ch, cmd, reply, 10);
        break;
    }

    case CMD_CAN_TEST: {
        // Explicit test signature + standard ID + DLC + data.
        reply[0] = 1;
        if (len >= 7 && !memcmp(payload, "LOOP", 4) &&
            payload[6] <= 8 && len == 7u + payload[6]) {
            uint16_t id = payload[4] | ((uint16_t)payload[5] << 8);
            reply[0] = CAN1_TestSilent(id, payload + 7, payload[6]);
        }
        (void)Protocol_Send(ch, cmd, reply, 1);
        break;
    }

    case 0x0e:
        CAN1_Periodic(payload,len,reply);
        (void)Protocol_Send(ch,cmd,reply,24);
        break;
    case 0x0d: {
        uint32_t counters[6];
        RS485_Diagnostics(counters);
        (void)Protocol_Send(ch, cmd, (const uint8_t *)counters, sizeof counters);
        break;
    }
    case CMD_RS485_STATS: {
        const tRs485Stats *rs = RS485_Stats();
        memcpy(reply, &rs->tx_bytes, 4);
        memcpy(reply + 4, &rs->tx_dropped, 4);
        memcpy(reply + 8, &rs->rx_bytes, 4);
        reply[12] = RS485_TxState();
        (void)Protocol_Send(ch, cmd, reply, 13);
        break;
    }

#ifdef XHUB_HW_V12
    case CMD_TYPEC_STATUS:
        if (len == 0u) {
            reply[0] = Board_TypeC_Status();
            (void)Protocol_Send(ch, cmd, reply, 1u);
        }
        break;
#endif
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
            // An overlapping A5 A5 5A sequence starts at the second A5.
            parser_reset(p);
            if (b == PROTO_SOF0) p->buf[p->len++] = b;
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
