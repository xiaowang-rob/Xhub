"""Exercise real USB vendor and protocol C with a simulated stalled IN endpoint."""
import re,sys,subprocess,tempfile,shutil
from pathlib import Path
gcc=shutil.which('gcc') or next(Path('C:/app/pro').glob('CLion */bin/mingw/bin/gcc.exe'))
for candidate,src in enumerate(sys.argv[1:]):
    src=Path(src).resolve()
    vendor=src/'BSP/usb/core'
    core=src/'User/core'
    def read(p):
        return re.sub(r'^#include ".*?".*$','',p.read_text(encoding='utf8'),flags=re.M)
    size=int(re.search(r'#define CFG_TUD_VENDOR_TX_BUFSIZE\s+(\d+)',read(vendor/'tusb_config.h'))[1])
    code=r"""
#include <stdint.h>
#include <string.h>
#include <stdbool.h>
#include <stdio.h>
#include <assert.h>
typedef struct {int x;} CanRxMsg;
#define Board_Led_Get() false
#define Board_Hub_AssertReset()
#define Board_Hub_ReleaseReset()
#define Core_IdentifyLed(...)
#define Delay_Ms(...)
#define Delay_Us(...)
#define CFG_TUD_VENDOR_RX_EPSIZE 64
static uint8_t wire[64000], reply[64000];
static unsigned pos,avail,tx,used,blocked;
#define tud_ready() true
#define tud_vendor_mounted() true
#define tud_vendor_available() (avail-pos)
#define tud_vendor_write_available() (CFG_TUD_VENDOR_TX_BUFSIZE-used)
#define tud_vendor_write_flush()
uint32_t tud_vendor_read(uint8_t *buf,unsigned n){
    if(n>avail-pos)n=avail-pos;
    memcpy(buf,wire+pos,n);pos+=n;return n;
}
uint32_t tud_vendor_write(const uint8_t *buf,unsigned n){
    assert(used+n<=CFG_TUD_VENDOR_TX_BUFSIZE);
    memcpy(reply+tx,buf,n);tx+=n;used+=n;
    if(!blocked){used-=used>64?64:used;blocked=1;}
    return n;
}
"""
    code+='\n'.join(read(core/f) for f in ['protocol.h','can_bus.h','rs485.h'])
    code+=read(vendor/'bsp_usb_vendor.h')+read(vendor/'bsp_usb_vendor.c')+read(core/'protocol.c')
    code+=r"""
#if FIX
void CAN1_RxStats(CanRxStats *p){memset(p,0,sizeof(*p));}
void CAN1_QueueStats(CanQueueStats *p){memset(p,0,sizeof(*p));}
#endif
uint32_t CAN1_Baud(void){return 500000;}
uint32_t RS485_Baud(void){return 115200;}
uint8_t RS485_Format(void){return 0;}
uint8_t RS485_Configure(uint32_t n,uint8_t f){return 0;}
uint8_t CAN1_SetBaud(uint32_t n){return 0;}
uint8_t RS485_TxState(void){return 0;}
uint8_t CAN1_TestSilent(uint16_t id,const uint8_t *p,uint8_t n){return 0;}
bool CAN1_Send(uint32_t id,bool ext,const uint8_t *p,uint8_t n){return false;}
bool RS485_Send(const uint8_t *p,uint16_t n){return false;}
const tCanStats *CAN1_Stats(void){static tCanStats a;return &a;}
const tRs485Stats *RS485_Stats(void){static tRs485Stats a;return &a;}
static void test(unsigned len,unsigned frames,unsigned step){
    Protocol_Init();pos=avail=tx=used=blocked=0;
    unsigned span=len+7;
    for(unsigned i=0;i<frames;i++){
        uint8_t *p=wire+i*span;
        p[0]=165;p[1]=90;p[2]=1;p[3]=len;p[4]=len>>8;
        for(unsigned j=0;j<len;j++)p[j+5]=i+j;
        uint16_t crc=Protocol_Crc16(p+2,len+3);
        p[len+5]=crc;p[len+6]=crc>>8;
    }
    while(avail<frames*span){
        if(avail-pos+step>256){
            used=used>64?used-64:0;
#if FIX
            bsp_usb_vendor_poll();
#endif
            continue;
        }
        avail+=step;
        if(avail>frames*span)avail=frames*span;
        tud_vendor_rx_cb(0,NULL,0);
    }
#if FIX
    for(unsigned i=0;pos<avail && i<10000;i++){
        used=used>64?used-64:0;
        bsp_usb_vendor_poll();
    }
    assert(pos==avail && tx==frames*span && Protocol_Stats()->tx_dropped==0);
    for(unsigned i=0;i<frames;i++){
        uint8_t *p=reply+i*span;
        assert(p[2]==129 && !memcmp(p+5,wire+i*span+5,len));
        assert(Protocol_Crc16(p+2,len+3)==(p[len+5]|(p[len+6]<<8)));
    }
#else
    assert(tx==2*span && Protocol_Stats()->tx_dropped==2);
#endif
}
int main(void){
    test(256,4,64);
#if FIX
    for(unsigned n=0;n<=256;n++)
        for(unsigned step=1;step<=64;step*=2)test(n,32,step);
    puts("S1: all 1799 length/chunk cases passed, ordered, zero missing and valid CRC");
#else
    puts("RC2: 4 requests -> 2 replies, 2 dropped");
#endif
}
"""
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
        exe=Path(d)/'test.exe'
        subprocess.run([str(gcc),'-x','c','-std=c11','-O2','-DFIX='+str(candidate),'-DCFG_TUD_VENDOR_TX_BUFSIZE='+str(size),'-o',str(exe),'-'],input=code.encode(),check=True)
        subprocess.run([exe],timeout=10,check=True)
