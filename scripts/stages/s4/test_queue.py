from pathlib import Path
import shutil,subprocess,tempfile,sys
core=Path(sys.argv[1])/'User/core'
s=(core/'can_bus.c').read_text(encoding='utf8')
h=(core/'can_bus.h').read_text(encoding='utf8')
c=r"""
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <stdio.h>
#define CAN_Id_Extended 4
#define CAN_Id_Standard 0
#define CAN_RTR_Data 0
#define CAN_TXMI0R_TXRQ 1u
#define CAN_TSTATR_TME0 (1u<<26)
#define CAN_TSTATR_RQCP0 1u
#define CAN_TSTATR_TXOK0 2u
#define CAN_TSTATR_ABRQ0 128u
typedef struct {uint32_t StdId,ExtId;uint8_t IDE,RTR,DLC,Data[8];} CanTxMsg;
typedef struct {uint32_t TXMIR,TXMDTR,TXMDLR,TXMDHR;} Mail;
static struct {uint32_t TSTATR; Mail sTxMailBox[3];} ctrl;
#define CAN1 (&ctrl)
static uint32_t now;
static uint32_t bsp_usb_millis(void){return now;}
"""
c+=h[h.index('typedef struct'):h.index('bool CAN1_Init')]
c+='static struct {tCanStats stats;} can1;\n'
c+=s[s.index('static uint32_t configured_baud;'):s.index('static void can1_apply_filter')]
c+=s[s.index('bool CAN1_Send('):s.index('// Only enter this test')]
c+=r"""
static void state(uint32_t done,uint32_t ok){
    ctrl.TSTATR=0;
    for(unsigned i=0;i<3;i++){
        if(!(tx.active&(1u<<i)) || (done&(1u<<i)))ctrl.TSTATR|=CAN_TSTATR_TME0<<i;
        if(done&(1u<<i))ctrl.TSTATR|=((ok&(1u<<i))?3u:1u)<<(8*i);
    }
}
static bool send(unsigned id){
    state(0,0);
    uint8_t p[8]={0};
    memcpy(p,&id,4);
    return CAN1_Send(id&2047,false,p,8);
}
int main(void){
    configured_baud=500000;
    for(unsigned i=0;i<16;i++)assert(send(i));
    assert(!send(16));
    for(unsigned i=0;i<100000;i++){
        unsigned slot=i%3;
        Mail *m=&ctrl.sTxMailBox[slot];
        assert(m->TXMDLR==i && m->TXMDTR==8 && m->TXMIR==(((i&2047)<<21)|1));
        state(1u<<slot,7);CAN1_Task();
        assert(send(i+16) && tx_depth()==16);
    }
    state(7,5);CAN1_Task();
    assert(tx.completed==100002 && tx.failed==1 && tx_depth()==13);
    now=301;state(0,0);CAN1_Task();
    assert(tx.aborting==7 && tx_depth()==3);
    state(7,0);CAN1_Task();
    assert(tx.failed==14 && !tx_depth());
    now=UINT32_MAX-100;assert(send(5));
    now=1;state(0,0);CAN1_Task();assert(!tx.aborting);
    now=200;state(0,0);CAN1_Task();assert(tx.aborting==1);
    state(1,1);CAN1_Task();state(0,0);
    CanQueueStats q;
    CAN1_QueueStats(&q);
    assert(q.completed==100003 && q.accepted==q.completed+q.failed+q.pending);
    assert(q.peak==16 && q.rejected==1 && !q.mailboxes && !q.pending);
    puts("Queue PASS: 100000 refills, full, failure, simultaneous retirement, timeout, wrap");
}
"""
gcc=shutil.which('gcc') or next(Path('C:/app/pro').glob('CLion */bin/mingw/bin/gcc.exe'))
with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
    exe=Path(d)/'queue.exe'
    subprocess.run([str(gcc),'-x','c','-O2','-o',str(exe),'-'],input=c.encode(),check=True)
    subprocess.run([exe],check=True,timeout=5)
