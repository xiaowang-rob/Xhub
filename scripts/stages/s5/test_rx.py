from pathlib import Path
import sys,subprocess,shutil,tempfile
core=Path(sys.argv[1])/'User/core'
s=(core/'can_bus.c').read_text(encoding='utf8')
h=(core/'can_bus.h').read_text(encoding='utf8')
c=r"""
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <assert.h>
#include <stddef.h>
#define CAN_RX_QUEUE_SIZE 512u
#define CAN_RFIFO0_FOVR0 16u
#define RESET 0
#define CAN_GetITStatus(...) 1
#define CAN_MessagePending(...) pending
#define CAN_Receive(dev,fifo,p) do{(p)->id=seq++;pending--;}while(0)
typedef struct{uint32_t id;} CanRxMsg;
static struct {unsigned RFIFO0;} device;
#define CAN1 (&device)
static unsigned pending,seq;
"""
c+=h[h.index('typedef struct'):h.index('bool CAN1_Init')]
c+=s[s.index('static struct {'):s.index('static uint32_t configured_baud')]
c+=s[s.index('bool CAN1_Receive('):s.index('bool CAN1_SetFilter')]
c+=s[s.index('void CAN1_RxStats('):s.index('void CAN1_TxIrqHandler(')]
c+=r"""
int main(void){
    CanRxStats q;
    CanRxMsg m;
    for(unsigned j=0;j<2000;j++){
        unsigned n=seq;
        pending=550;
        CAN1_RxIrqHandler();
        CAN1_RxStats(&q);
        assert(q.capacity==511 && q.peak==511 && q.depth==511);
        assert(q.buffered==(j+1)*511 && q.dropped==(j+1)*39);
        for(unsigned i=0;i<511;i++)assert(CAN1_Receive(&m) && m.id==n+i);
        assert(!CAN1_Receive(&m));
    }
    device.RFIFO0=16;pending=1;CAN1_RxIrqHandler();CAN1_RxStats(&q);
    assert(q.hw_overruns==1 && q.depth==1);
    puts("RX PASS 1100000 frames, wrap, overflow, exact counters, ordering");
}
"""
gcc=shutil.which('gcc') or next(Path('C:/app/pro').glob('CLion */bin/mingw/bin/gcc.exe'))
with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
    exe=Path(d)/'rx.exe'
    subprocess.run([str(gcc),'-x','c','-O2','-o',str(exe),'-'],input=c.encode(),check=True)
    subprocess.run([exe],check=True,timeout=5)
