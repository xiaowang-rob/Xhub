#include "usb_monitor.h"
#include "tusb.h"
#include "bsp_usb.h"
#include "board.h"
#include "protocol.h"
#include "can_bus.h"
#include "rs485.h"
#include <string.h>

// Only main-loop code touches the mirror. No OUT endpoint or command parser.
// Idle clients leave at most one heartbeat in flight. Expire stale readers.
enum { TAP=1, STATUS_SIZE=44, RESERVE=STATUS_SIZE+7 };
static uint32_t last_read, last_status, drops;
static bool listening, probe;

void tud_vendor_tx_cb(uint8_t idx, uint32_t count) {
    if (idx!=TAP || !count) return;
    last_read=bsp_usb_millis();
    listening=true;
    probe=false;
}

static bool room(uint16_t size) {
    if (!listening) return false;
    if (tud_vendor_n_write_available(TAP) >= size+RESERVE) return true;
    ++drops;
    return false;
}

static void send_frame(uint8_t cmd, const uint8_t *data, uint16_t len) {
    uint8_t packet[PROTO_MAX_PAYLOAD+7];
    packet[0]=0xa5; packet[1]=0x5a; packet[2]=cmd;
    packet[3]=(uint8_t)len; packet[4]=(uint8_t)(len>>8);
    memcpy(packet+5,data,len);
    uint16_t crc=Protocol_Crc16(packet+2,len+3);
    packet[5+len]=(uint8_t)crc; packet[6+len]=(uint8_t)(crc>>8);
    if (tud_vendor_n_write(TAP,packet,len+7)!=len+7) ++drops;
}

void Monitor_Queued(uint8_t cmd,const uint8_t *data,uint16_t len) {
    if (len<=PROTO_MAX_PAYLOAD && room(len+7)) send_frame(cmd,data,len);
}

void Monitor_Received(const uint8_t *frame,uint16_t len) {
    // Reuse the controller's CRC-protected RX event, never copy its replies.
    if (room(len) && tud_vendor_n_write(TAP,frame,len)!=len) ++drops;
}

void Monitor_Poll(void) {
    if (!tud_ready() || !tud_vendor_n_mounted(TAP)) {
        listening=probe=false;
        return;
    }
    const uint32_t now=bsp_usb_millis();
    if (listening && now-last_read>300u) {
        listening=false;
        tud_vendor_n_write_clear(TAP);
    }
    if (!listening && probe) return;
    if (now-last_status>=200u && tud_vendor_n_write_available(TAP)>=RESERVE) {
        last_status=now;
        probe=true;
        uint8_t p[STATUS_SIZE];
        uint32_t fields[4]={now,drops,CAN1_Baud(),RS485_Baud()};
        memcpy(p,fields,sizeof fields);
        p[16]=RS485_Format();
#ifdef XHUB_HW_V12
        p[17]=Board_TypeC_Status();
#else
        p[17]=0xff; // No Type-C detector. PC12 drives RS485 DE on v1.0.
#endif
        const tCanStats *cs=CAN1_Stats();
        p[18]=cs->tec; p[19]=cs->rec;
        CAN1_MonitorSnapshot(p+20);
        send_frame(0x98,p,sizeof p);
    }
    tud_vendor_n_write_flush(TAP);
}
