"""Run the actual S3 rate setters against host register stubs. Pass the patched Xhub directory."""
from pathlib import Path
import sys,shutil,subprocess,tempfile
core=Path(sys.argv[1])/'User/core'
can=(core/'can_bus.c').read_text(encoding='utf8')
rs=(core/'rs485.c').read_text(encoding='utf8')
c=r"""
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <stdio.h>
#define CAN1_BIT_TQ 16
#define CAN_TSTATR_TME 0x1c000000
#define CAN_BS2_2tq 1
#define CAN_FIFO0 0
#define CAN1 (&controller)
#define USART3 (&uart)
#define DISABLE 0
#define USART_CTLR1_UE 0x2000
#define USART_CTLR1_M 0x1000
#define USART_CTLR1_PCE 0x400
#define USART_CTLR1_PS 0x200
#define USART_CTLR2_STOP 0x3000
#define USART_CTLR2_STOP_1 0x2000
#define RS485_RX_BUFFER_SIZE 512
#define DMA_GetCurrDataCounter(x) 512
#define USART_Cmd(x,y) ((void)0)
#define CAN_MessagePending(x,y) 0
typedef struct {uint32_t PCLK1_Frequency;} RCC_ClocksTypeDef;
static struct {uint32_t TSTATR,BTIMR;} controller={CAN_TSTATR_TME,0};
static struct {uint32_t CTLR1,CTLR2,BRR;} uart={0};
static struct {int head,tail;} can1;
static struct {int tx_active,rx_read_pos;} rs485;
static int rs485_tx_used(void){return 0;}
static uint32_t configured_baud=500000;
static int fail;
static bool CAN1_Init(uint32_t rate){return false;}
static void CAN1_Task(void){}
static unsigned tx_depth(void){return 0;}
static bool can1_mode(uint32_t t){controller.BTIMR=t; if(fail){fail--;return false;}return true;}
static void RCC_GetClocksFreq(RCC_ClocksTypeDef *x){x->PCLK1_Frequency=48000000;}
"""
c+=can[can.index('static uint32_t bit_quanta'):can.index('bool CAN1_Init(')]
c+=can[can.index('uint8_t CAN1_SetBaud'):can.index('uint8_t CAN1_TestSilent')]
c+=rs[rs.index('static uint32_t current_rate'):rs.index('void RS485_Init(')]
c+=r"""
int main(){
    unsigned rates[]={10000,20000,50000,100000,125000,250000,500000,800000,1000000};
    for(int i=0;i<9;i++){
        assert(!CAN1_SetBaud(rates[i]));
        unsigned v=controller.BTIMR;
        unsigned tq=3+((v>>16)&15)+((v>>20)&7);
        assert(tq*((v&1023)+1)*rates[i]==48000000);
    }
    assert(CAN1_SetBaud(0)==1);
    controller.TSTATR=0;
    assert(CAN1_SetBaud(250000)==2);
    controller.TSTATR=CAN_TSTATR_TME;
    unsigned old=controller.BTIMR;
    fail=1;
    assert(CAN1_SetBaud(250000)==3 && configured_baud==1000000 && old==controller.BTIMR);
    unsigned baud[]={1200,2400,4800,9600,19200,38400,57600,115200,230400,460800,921600,1000000,1500000,2000000};
    for(int i=0;i<14;i++)for(unsigned f=0;f<4;f++){
        assert(!RS485_Configure(baud[i],f));
        unsigned real=48000000/uart.BRR;
        assert(real>baud[i]*99/100 && real<baud[i]*101/100);
        assert(!!(uart.CTLR1&USART_CTLR1_PCE)==(f==1||f==2));
        assert(!!(uart.CTLR1&USART_CTLR1_PS)==(f==2));
        assert(!!(uart.CTLR2&USART_CTLR2_STOP)==(f==3));
    }
    rs485.tx_active=1;
    assert(RS485_Configure(9600,0)==2 && RS485_Baud()==2000000);
    assert(RS485_Configure(0,0)==1 && RS485_Configure(9600,4)==1);
    puts("PASS: 9 CAN rates, rollback, busy, invalid, 56 serial settings");
}
"""
gcc=shutil.which('gcc') or next(Path('C:/app/pro').glob('CLion */bin/mingw/bin/gcc.exe'))
with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
    exe=Path(d)/'rates.exe'
    subprocess.run([str(gcc),'-x','c','-std=c11','-O2','-o',str(exe),'-'],input=c.encode(),check=True)
    subprocess.run([exe],check=True)
