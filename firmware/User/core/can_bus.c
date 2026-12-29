// ============================================================
// can_bus.c — CAN1 驱动（PB8/PB9，经典 CAN 2.0B）
//
// 接收：RX0 中断 -> 环形队列 -> CAN1_Receive()。
// 发送：mailbox，非阻塞。
// 错误：SCE 中断更新 TEC/REC 与 Bus-Off 计数。
// ============================================================
#include "can_bus.h"
#include "board.h"

#include <stddef.h>
#include <string.h>
#include "bsp_usb.h"

// ---------- 本板配置 ----------
#define CAN1_BIT_TQ 18u
#define CAN_RX_QUEUE_SIZE 512u

_Static_assert((CAN_RX_QUEUE_SIZE & (CAN_RX_QUEUE_SIZE - 1u)) == 0u,
               "CAN RX queue size must be a power of two");

// ---------- 实例 ----------
static struct {
    CanRxMsg queue[CAN_RX_QUEUE_SIZE];
    volatile uint16_t head;
    volatile uint16_t tail;
    volatile uint32_t hw_overruns;
    volatile uint16_t peak;
    tCanStats stats;
} can1;

// ---------- 内部函数 ----------
static uint32_t configured_baud;

// The foreground exclusively owns TX. TME interrupts stay disabled.
// Capacity includes outstanding mailboxes. At 10 kbit/s allow a full
// queue of stuffed frames to drain before expiring unsent commands.
#define TX_CAP 16u
#define TX_MAX_AGE_MS 300u
typedef struct {
    CanTxMsg msg;
    uint32_t queued_at;
} PendingTx;
static struct {
    PendingTx entries[TX_CAP];
    uint32_t started[3];
    uint32_t completed, failed;
    uint8_t head, count, active, peak, aborting;
} tx;

static uint8_t active_count(void) {
    return (tx.active & 1u) + ((tx.active >> 1) & 1u) + (tx.active >> 2);
}

static uint8_t tx_depth(void) {
    return tx.count + active_count();
}

/* TIM3 owns mailbox 2 while active or aborting. Foreground serializes
 * commands by masking TIM3 only. There is never a backlog of periodic frames. */
static struct {
    volatile uint8_t active, pending, reason;
    uint16_t period;
    uint32_t token, heartbeat, mir, dlc, low, high;
    volatile uint32_t submitted, completed, skipped;
} periodic;

static bool periodic_busy(void) {
    return periodic.active || periodic.pending;
}

static void periodic_retire(void) {
    if (!periodic.pending) return;
    uint32_t s = CAN1->TSTATR;
    if (!(s & CAN_TSTATR_RQCP2)) return;
    if (s & CAN_TSTATR_TXOK2) ++periodic.completed;
    CAN1->TSTATR = CAN_TSTATR_RQCP2;
    periodic.pending = 0;
}

static void periodic_stop(uint8_t why) {
    periodic.active = 0;
    periodic.reason = why;
    TIM_Cmd(TIM3, DISABLE);
    TIM_ClearITPendingBit(TIM3,TIM_IT_Update);
    periodic_retire();
    if (periodic.pending) CAN1->TSTATR = CAN_TSTATR_ABRQ2;
}

static void periodic_watch(void) {
    if (!periodic.active) return;
    if (bsp_usb_millis()-periodic.heartbeat >= 500u) periodic_stop(1);
    else if (CAN1->ERRSR & CAN_ERRSR_BOFF) periodic_stop(2);
}

void TIM3_IRQHandler(void) __attribute__((interrupt("WCH-Interrupt-fast")));
void TIM3_IRQHandler(void) {
    if (TIM_GetITStatus(TIM3,TIM_IT_Update)==RESET) return;
    TIM_ClearITPendingBit(TIM3,TIM_IT_Update);
    periodic_watch();
    if (!periodic.active) return;
    periodic_retire();
    if (periodic.pending || !(CAN1->TSTATR & CAN_TSTATR_TME2)) {
        if (periodic.pending) CAN1->TSTATR = CAN_TSTATR_ABRQ2;
        ++periodic.skipped;
        return;
    }
    CAN1->sTxMailBox[2].TXMIR = periodic.mir;
    CAN1->sTxMailBox[2].TXMDTR = periodic.dlc;
    CAN1->sTxMailBox[2].TXMDLR = periodic.low;
    CAN1->sTxMailBox[2].TXMDHR = periodic.high;
    periodic.pending = 1;
    ++periodic.submitted;
    CAN1->sTxMailBox[2].TXMIR |= CAN_TXMI0R_TXRQ;
}

static void periodic_lock(void) {
    NVIC_DisableIRQ(TIM3_IRQn);
    __asm__ volatile("fence" ::: "memory");
}
static void periodic_unlock(void) {
    __asm__ volatile("fence" ::: "memory");
    NVIC_EnableIRQ(TIM3_IRQn);
}

// Foreground-only reader. Do not renew, retire or change the timer task.
void CAN1_MonitorSnapshot(uint8_t out[24]) {
    periodic_lock();
    uint16_t period = periodic.active ? periodic.period : 0;
    uint32_t mir = periodic.mir;
    uint32_t words[4] = {periodic.completed, periodic.skipped, periodic.low, periodic.high};
    uint8_t dlc = periodic.dlc;
    periodic_unlock();
    bool ext = (mir & CAN_Id_Extended) != 0;
    uint32_t id = mir >> (ext ? 3 : 21);
    memcpy(out, &period, 2);
    memcpy(out+2, &id, 4);
    memcpy(out+6, words, sizeof words);
    out[22] = dlc;
    out[23] = (ext ? 1u : 0u) | (mir & CAN_RTR_Remote);
}

void CAN1_PeriodicPoll(bool online) {
    if (!periodic_busy()) return;
    if (periodic.active && online && bsp_usb_millis()-periodic.heartbeat < 500u) return;
    periodic_lock();
    if (periodic.active && !online) periodic_stop(3);
    periodic_watch();
    periodic_retire();
    periodic_unlock();
}

// Classic CAN wire format matches RX: flags, little-endian ID, DLC, data.
typedef struct {
    uint32_t id;
    uint8_t flags, dlc;
    const uint8_t *data;
} CanWire;

static bool decode_wire(const uint8_t *p, uint16_t len, bool legacy, CanWire *f) {
    unsigned header = legacy ? 3u : 6u;
    if (len < header) return false;
    f->flags = legacy ? 0 : p[0];
    f->id = 0;
    memcpy(&f->id, p + (legacy ? 0 : 1), legacy ? 2 : 4);
    f->dlc = p[header-1];
    f->data = p + header;
    return f->flags <= 3 && f->dlc <= 8 &&
           f->id <= ((f->flags & 1) ? 0x1fffffffu : 0x7ffu) &&
           len == header + ((f->flags & 2) ? 0 : f->dlc);
}

static uint32_t can_mir(uint32_t id, bool ext, bool rtr) {
    return (ext ? (id << 3) | CAN_Id_Extended : id << 21) |
           (rtr ? CAN_RTR_Remote : CAN_RTR_Data);
}

// op 0 query, 1 arm, 2 replace, 3 renew, 4 stop. No implicit re-arm.
void CAN1_Periodic(const uint8_t *p, uint16_t len, uint8_t reply[24]) {
    uint8_t op = len ? p[0] : 255, status = 0;
    uint32_t token=0;
    // Bit 7 selects the full header for arm/replace only.
    bool full = op == 0x81 || op == 0x82;
    if (full) op &= 0x7f;
    uint16_t period=0;
    CanWire f = {0};
    if (len>=5) memcpy(&token,p+1,4);
    if (len>=7) memcpy(&period,p+5,2);
    periodic_lock();
    periodic_watch();
    periodic_retire();
    if (op==0 && len==1) { /* read-only */ }
    else if (!token || op<1 || op>4) status=1;
    else if (op>=3 && len!=5) status=1;
    else if (op<=2 && (len<7 || !decode_wire(p+7,len-7,!full,&f) ||
             period<200 || period>60000 || !configured_baud ||
             period < (((f.flags & 1) ? 175000000u : 150000000u)+configured_baud-1u)/configured_baud)) status=1;
    else if (op==1 && (periodic_busy() || tx_depth() ||
             !(CAN1->TSTATR & CAN_TSTATR_TME2) || (CAN1->ERRSR & CAN_ERRSR_BOFF))) status=2;
    else if (op!=1 && (token!=periodic.token || !periodic.active)) status=3;
    else if (op==4) periodic_stop(0);
    else if (op==3) periodic.heartbeat=bsp_usb_millis();
    else {
        bool restart = op==1 || period!=periodic.period;
        if (op==1) {
            RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM3,ENABLE);
            TIM_Cmd(TIM3,DISABLE);
            CAN1->TSTATR=CAN_TSTATR_RQCP2;
            periodic.submitted=periodic.completed=periodic.skipped=0;
            periodic.token=token;
            periodic.reason=0;
        }
        uint8_t data[8]={0};
        if (!(f.flags & 2)) memcpy(data,f.data,f.dlc);
        memcpy(&periodic.low,data,4);
        memcpy(&periodic.high,data+4,4);
        periodic.mir=can_mir(f.id, f.flags & 1, f.flags & 2);
        periodic.dlc=f.dlc;
        periodic.period=period;
        periodic.heartbeat=bsp_usb_millis();
        periodic.active=1;
        if (restart) {
            TIM_Cmd(TIM3,DISABLE);
            TIM_TimeBaseInitTypeDef tb={0};
            tb.TIM_Prescaler=143u;
            tb.TIM_Period=period-1u;
            tb.TIM_ClockDivision=TIM_CKD_DIV1;
            tb.TIM_CounterMode=TIM_CounterMode_Up;
            TIM_TimeBaseInit(TIM3,&tb);
            TIM_SetCounter(TIM3,0);
            TIM_ClearITPendingBit(TIM3,TIM_IT_Update);
            NVIC_ClearPendingIRQ(TIM3_IRQn);
            TIM_ITConfig(TIM3,TIM_IT_Update,ENABLE);
            TIM_Cmd(TIM3,ENABLE);
        }
    }
    reply[0]=op; reply[1]=status;
    memcpy(reply+2,&periodic.period,2);
    uint32_t words[5]={periodic.token,periodic.submitted,periodic.completed,
        periodic.skipped,periodic.active | (periodic.pending<<1) | (periodic.reason<<8)};
    memcpy(reply+4,words,sizeof words);
    periodic_unlock();
}


static void pop_tx(void) {
    tx.head = (tx.head + 1u) % TX_CAP;
    tx.count--;
}

// Select the exact mailbox whose completion we retired. The vendor
// auto-selector could reuse a different mailbox that just finished.
static void submit_tx(unsigned i, const PendingTx *entry) {
    const CanTxMsg *m = &entry->msg;
    uint32_t low, high;
    memcpy(&low, m->Data, 4);
    memcpy(&high, m->Data+4, 4);
    CAN1->sTxMailBox[i].TXMIR = can_mir(m->IDE ? m->ExtId : m->StdId, m->IDE, m->RTR);
    CAN1->sTxMailBox[i].TXMDTR = m->DLC;
    CAN1->sTxMailBox[i].TXMDLR = low;
    CAN1->sTxMailBox[i].TXMDHR = high;
    tx.started[i] = entry->queued_at;
    tx.active |= 1u << i;
    CAN1->sTxMailBox[i].TXMIR |= CAN_TXMI0R_TXRQ;
}

void CAN1_Task(void) {
    if (!tx.count && !tx.active) return;
    uint32_t now = bsp_usb_millis();
    uint32_t status = CAN1->TSTATR;
    for (unsigned i=0; i<3; i++) {
        unsigned bit = 1u << i;
        if (!(tx.active & bit)) continue;
        uint32_t done = CAN_TSTATR_RQCP0 << (8*i);
        if (status & done) {
            if (status & (CAN_TSTATR_TXOK0 << (8*i))) tx.completed++;
            else tx.failed++;
            CAN1->TSTATR = done;
            tx.active &= ~bit;
            tx.aborting &= ~bit;
        } else if (!(tx.aborting & bit) && now-tx.started[i] >= TX_MAX_AGE_MS) {
            CAN1->TSTATR = CAN_TSTATR_ABRQ0 << (8*i);
            tx.aborting |= bit;
        }
    }
    while (tx.count && now-tx.entries[tx.head].queued_at >= TX_MAX_AGE_MS) {
        tx.failed++;
        pop_tx();
    }
    for (unsigned i=0; i<3 && tx.count; i++) {
        if (i==2 && periodic_busy()) continue;
        if ((tx.active & (1u<<i)) || !(status & (CAN_TSTATR_TME0 << i))) continue;
        submit_tx(i,&tx.entries[tx.head]);
        pop_tx();
    }
}

void CAN1_QueueStats(CanQueueStats *out) {
    CAN1_Task();
    *out=(CanQueueStats){can1.stats.tx_frames,tx.completed,can1.stats.tx_failed,
                         tx.failed,can1.stats.rx_dropped,tx_depth(),TX_CAP,tx.peak,active_count()};
}

static void can1_apply_filter(uint32_t id, uint32_t mask) {
    CAN_FilterInitTypeDef filter = {0};

    filter.CAN_FilterNumber = 0;
    filter.CAN_FilterMode = CAN_FilterMode_IdMask;
    filter.CAN_FilterScale = CAN_FilterScale_32bit;
    // 标准帧 ID 位于 32 位过滤器的 bit[31:21]
    filter.CAN_FilterIdHigh = (uint16_t)((id & 0x7FFu) << 5);
    filter.CAN_FilterIdLow = 0;
    filter.CAN_FilterMaskIdHigh = (uint16_t)((mask & 0x7FFu) << 5);
    filter.CAN_FilterMaskIdLow = 0;
    filter.CAN_FilterFIFOAssignment = CAN_Filter_FIFO0;
    filter.CAN_FilterActivation = ENABLE;
    CAN_FilterInit(&filter);
}

static void can1_update_errors(void) {
    uint32_t errsr = CAN1->ERRSR; // CH32: TEC[23:16], REC[31:24]

    can1.stats.tec = (uint8_t)((errsr & CAN_ERRSR_TEC) >> 16);
    can1.stats.rec = (uint8_t)((errsr & CAN_ERRSR_REC) >> 24);
    can1.stats.error_passive = (errsr & CAN_ERRSR_EPVF) != 0u;
    if (errsr & CAN_ERRSR_BOFF) {
        can1.stats.bus_off++;
    }
}

// ---------- 对外接口 ----------
uint32_t CAN1_Baud(void) { return configured_baud; }

static uint32_t bit_quanta(uint32_t rate) {
    return rate == 800000u ? 15u : CAN1_BIT_TQ;
}

bool CAN1_Init(uint32_t baudrate) {
    const uint32_t tq = bit_quanta(baudrate);
    CAN_InitTypeDef can = {0};
    NVIC_InitTypeDef nvic = {0};
    uint32_t divisor;
    RCC_ClocksTypeDef clocks;
    RCC_GetClocksFreq(&clocks);
    const uint32_t pclk = clocks.PCLK1_Frequency;

    if (baudrate == 0u || baudrate > (pclk / tq))
        return false;
    if ((pclk % (baudrate * tq)) != 0u)
        return false;

    divisor = pclk / (baudrate * tq);
    if (divisor == 0u || divisor > 1024u)
        return false;

    RCC_APB1PeriphClockCmd(RCC_APB1Periph_CAN1, ENABLE);
    configured_baud = 0;
#ifdef XHUB_HW_V12
    Board_CAN_Standby(true);
#endif
    CAN_DeInit(CAN1);
    memset(&tx,0,sizeof(tx));

    can.CAN_Prescaler = (uint16_t)divisor;
    can.CAN_Mode = CAN_Mode_Normal;
    can.CAN_SJW = CAN_SJW_1tq;
    can.CAN_BS1 = tq == 15 ? CAN_BS1_12tq : CAN_BS1_15tq;
    can.CAN_BS2 = CAN_BS2_2tq;
    can.CAN_TTCM = DISABLE;
    can.CAN_ABOM = ENABLE; // Bus-Off 自动恢复
    can.CAN_AWUM = DISABLE;
    can.CAN_NART = DISABLE;
    can.CAN_RFLM = DISABLE;
    // Preserve submission order when the first free mailbox is reused.
    can.CAN_TXFP = ENABLE;

    if (CAN_Init(CAN1, &can) != CAN_InitStatus_Success)
        return false;

    can1.hw_overruns = 0u;
    can1.peak = 0u;
    can1.head = 0u;
    can1.tail = 0u;
    can1.stats.rx_frames = 0u;
    can1.stats.rx_dropped = 0u;
    can1.stats.tx_frames = 0u;
    can1.stats.tx_failed = 0u;
    can1.stats.bus_off = 0u;
    can1.stats.tec = 0u;
    can1.stats.rec = 0u;
    can1.stats.error_passive = false;

    can1_apply_filter(0u, 0u); // 默认放行全部

    CAN_ITConfig(CAN1, CAN_IT_FMP0 | CAN_IT_ERR, ENABLE);

    nvic.NVIC_IRQChannel = USB_LP_CAN1_RX0_IRQn;
    nvic.NVIC_IRQChannelPreemptionPriority = 2;
    nvic.NVIC_IRQChannelSubPriority = 0;
    nvic.NVIC_IRQChannelCmd = ENABLE;
    NVIC_Init(&nvic);

    nvic.NVIC_IRQChannel = CAN1_SCE_IRQn;
    nvic.NVIC_IRQChannelPreemptionPriority = 3;
    NVIC_Init(&nvic);

#ifdef XHUB_HW_V12
    Board_CAN_Standby(false);
#endif
    configured_baud = baudrate;
    return true;
}

static bool enqueue_frame(uint32_t id, bool extended, bool remote, const uint8_t *data, uint8_t len) {
    CanTxMsg msg = {0};

    if (data == NULL || len > 8u)
        return false;

    if (extended) {
        if (id > 0x1FFFFFFFu)
            return false;
        msg.ExtId = id;
        msg.IDE = CAN_Id_Extended;
    } else {
        if (id > 0x7FFu)
            return false;
        msg.StdId = (uint16_t)id;
        msg.IDE = CAN_Id_Standard;
    }
    msg.RTR = remote ? CAN_RTR_Remote : CAN_RTR_Data;
    msg.DLC = len;
    if (!remote) memcpy(msg.Data, data, len);

    CAN1_Task();
    if (!configured_baud || tx_depth() >= TX_CAP) {
        can1.stats.tx_failed++;
        return false;
    }
    unsigned tail = (tx.head + tx.count) % TX_CAP;
    tx.entries[tail] = (PendingTx){msg,bsp_usb_millis()};
    tx.count++;
    if (tx_depth() > tx.peak) tx.peak = tx_depth();
    can1.stats.tx_frames++;
    CAN1_Task();
    return true;
}

// Only enter this test on an idle bench. Require both mode bits before
// queuing anything. Never exit silent mode with a pending test mailbox.
static bool can1_mode(uint32_t timing) {
    if (CAN_OperatingModeRequest(CAN1, CAN_OperatingMode_Initialization)
        != CAN_ModeStatus_Success)
        return false;
    CAN1->BTIMR = timing;
    return CAN_OperatingModeRequest(CAN1, CAN_OperatingMode_Normal)
               == CAN_ModeStatus_Success && CAN1->BTIMR == timing;
}

uint8_t CAN1_SetBaud(uint32_t rate) {
    if (periodic_busy()) return 2;
    switch (rate) {
    case 10000: case 20000: case 50000: case 100000: case 125000:
    case 250000: case 500000: case 800000: case 1000000: break;
    default: return 1;
    }
    if (!configured_baud) return CAN1_Init(rate) ? 0 : 3;
    if (configured_baud == rate) return 0;
    CAN1_Task();
    if (tx_depth()) return 2;
    if ((CAN1->TSTATR & CAN_TSTATR_TME) != CAN_TSTATR_TME ||
        can1.head != can1.tail || CAN_MessagePending(CAN1, CAN_FIFO0))
        return 2;
    RCC_ClocksTypeDef clocks;
    RCC_GetClocksFreq(&clocks);
    const uint32_t tq = bit_quanta(rate);
    const uint32_t div = clocks.PCLK1_Frequency / (rate*tq);
    if (!div || div > 1024 || clocks.PCLK1_Frequency % (rate*tq)) return 1;
    uint32_t previous = CAN1->BTIMR;
    uint32_t timing = ((uint32_t)CAN_BS2_2tq << 20) |
                      ((tq - 4u) << 16) | (div - 1u);
    if (!can1_mode(timing)) {
        if (!can1_mode(previous)) CAN1_Init(configured_baud);
        return 3;
    }
    configured_baud = rate;
    return 0;
}

uint8_t CAN1_TestSilent(uint16_t id, const uint8_t *data, uint8_t len) {
    if (periodic_busy()) return 2;
    if (!configured_baud || id > 0x7ffu || len > 8 || !data)
        return 1;
    CAN1_Task();
    if (tx_depth()) return 2;
    const uint32_t timing = CAN1->BTIMR;
    const uint32_t silent = (uint32_t)CAN_Mode_Silent_LoopBack << 30;
    if ((timing & silent) || (CAN1->TSTATR & CAN_TSTATR_TME) != CAN_TSTATR_TME ||
        can1.head != can1.tail || CAN_MessagePending(CAN1, CAN_FIFO0))
        return 2;

    uint8_t error = 3;
    if (can1_mode(timing | silent)) {
        error = 4;
        if (CAN1_Send(id, false, data, len)) {
            error = 5;
            // RX0 interrupt must publish the echo. Bound the wait even if
            // the timer or the CAN interrupt is unavailable.
            for (uint32_t left = 50000; left; --left) {
                if (can1.head != can1.tail &&
                    (CAN1->TSTATR & CAN_TSTATR_TME) == CAN_TSTATR_TME) {
                    if (can1_mode(timing))
                        return 0;
                    error = 6;
                    break;
                }
            }
        }
    }
    // Peripheral reset discards any pending mailbox before normal mode.
    return CAN1_Init(configured_baud) ? error : 7;
}

bool CAN1_Send(uint32_t id, bool extended, const uint8_t *data, uint8_t len) {
    return enqueue_frame(id, extended, false, data, len);
}

bool CAN1_SendWire(const uint8_t *payload, uint16_t len) {
    CanWire f;
    return decode_wire(payload, len, false, &f) &&
           enqueue_frame(f.id, f.flags & 1, f.flags & 2, f.data, f.dlc);
}

bool CAN1_Receive(CanRxMsg *message) {
    if (message == NULL || can1.head == can1.tail)
        return false;

    __asm__ volatile ("" ::: "memory");
    *message = can1.queue[can1.tail];
    __asm__ volatile ("" ::: "memory");
    can1.tail = (uint16_t)((can1.tail + 1u) & (CAN_RX_QUEUE_SIZE - 1u));
    return true;
}

bool CAN1_SetFilter(uint32_t id, uint32_t mask) {
    if ((id & ~0x7FFu) != 0u || (mask & ~0x7FFu) != 0u)
        return false;
    can1_apply_filter(id, mask);
    return true;
}

void CAN1_RxStats(CanRxStats *out) {
    // Main loop owns tail. Retry if the ISR published a frame during snapshot.
    uint16_t head;
    do {
        head = can1.head;
        __asm__ volatile ("" ::: "memory");
        *out = (CanRxStats){can1.stats.rx_frames,can1.stats.rx_dropped,can1.hw_overruns,
            (head - can1.tail) & (CAN_RX_QUEUE_SIZE - 1u),CAN_RX_QUEUE_SIZE - 1u,can1.peak,0};
        __asm__ volatile ("" ::: "memory");
    } while (head != can1.head);
}

void CAN1_RxIrqHandler(void) {
    if (CAN_GetITStatus(CAN1, CAN_IT_FMP0) == RESET)
        return;

    // 一次中断可能堆积多帧，取空 FIFO0。
    while (CAN_MessagePending(CAN1, CAN_FIFO0) > 0u) {
        // FOVR is sticky. Count observed overruns, not estimated lost frames.
        if (CAN1->RFIFO0 & CAN_RFIFO0_FOVR0) {
            can1.hw_overruns++;
            CAN1->RFIFO0 = CAN_RFIFO0_FOVR0;
        }
        CanRxMsg msg = {0};
        CAN_Receive(CAN1, CAN_FIFO0, &msg);

        uint16_t next = (uint16_t)((can1.head + 1u) & (CAN_RX_QUEUE_SIZE - 1u));
        if (next == can1.tail) {
            can1.stats.rx_dropped++;
            continue;
        }
        can1.queue[can1.head] = msg;
        uint16_t depth = (next - can1.tail) & (CAN_RX_QUEUE_SIZE - 1u);
        if (depth > can1.peak) can1.peak = depth;
        __asm__ volatile ("" ::: "memory");
        can1.head = next;
        can1.stats.rx_frames++;
    }
}

void CAN1_TxIrqHandler(void) {
    if (CAN_GetITStatus(CAN1, CAN_IT_TME) == RESET)
        return;
    CAN_ClearITPendingBit(CAN1, CAN_IT_TME);
}

void CAN1_SceIrqHandler(void) {
    if (CAN_GetITStatus(CAN1, CAN_IT_ERR) == RESET)
        return;
    can1_update_errors();
    CAN_ClearITPendingBit(CAN1, CAN_IT_ERR);
}

const tCanStats *CAN1_Stats(void) {
    return &can1.stats;
}
