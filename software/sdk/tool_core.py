from collections import deque
from pathlib import Path
import configparser, hashlib, os, queue, struct, subprocess, sys, threading, time
from xhub_monitor import Stream, describe
from xhub_probe import frame, can_tx, rs485_tx

ISP=Path('C:/app/pro/MRS-Studio3/MounRiver_Studio3/resources/app/resources/win32/components/WCH/Others/WCHISPTool/default/WCHISPTool_CH32Vxxx/WCHISPTool_CH32Vxxx.exe')
def isp_args(cfg, file, op):
    if op not in ('download','verify') or not ISP.is_file():
        raise ValueError('未找到 MRS 3 的 CH32V ISP 程序或操作无效')
    cfg,file=Path(cfg).resolve(),Path(file).resolve()
    if not cfg.is_file() or cfg.suffix.lower()!='.ini':
        raise ValueError('请选择 WCHISPTool 导出的 USB 配置 INI')
    raw=cfg.read_bytes()
    c=configparser.ConfigParser(interpolation=None)
    c.read_string(raw.decode('utf-16' if raw[:2] in (b'\xff\xfe',b'\xfe\xff') else 'utf-8-sig',errors='replace'))
    if c.get('Public','MCUName',fallback='').upper() not in ('CH32V307RCT','CH32V307RCT6'):
        raise ValueError('配置必须对应 CH32V307RCT6')
    opt=c['CH32VUICfg']
    if any(opt.get(k)!='0' for k in ('IsCodeProtect','IsEraseAllCFlash')) or any(opt.get('WRP'+str(i),'').upper()!='0XFF' for i in range(4)):
        raise ValueError('请关闭代码保护、写保护及全片擦除，重新导出 INI')
    if c['Public'].get('bMCULine')!='7' or c['Public'].get('bMCUType')!='113' or opt.get('bDnInterType')!='0':
        raise ValueError('仅支持 CH32V307RCT USB 配置')
    v=c['ISPValue'] if 'ISPValue' in c else {}
    if (v.get('IspMcuSeries')!='7' or v.get('IspMcuType')!='113' or v.get('UserMem')!='2'
        or any(v.get(k)!='0' for k in ('IsCodeProtect','IsEraseAllCFlash','IsEraseAllDFlash','IsClearDataFlash'))
        or any(v.get('WRP'+str(i),'').upper()!='FF' for i in range(4))):
        raise ValueError('需要 WCHISPTool 4.1 导出的 RCT USB 256K/64K 配置，请检查 ISPValue 及保护选项')
    if opt.get('UserMem','').replace(' ','').upper() not in ('ROM256KB+RAMX64KB','RAMX64KB+ROM256KB'):
        raise ValueError('需要 RAM 64 KB + ROM 256 KB 配置')
    if not file.is_file() or file.suffix.lower() not in ('.bin','.hex') or not file.stat().st_size:
        raise ValueError('请选择有效 BIN 或 HEX')
    if file.suffix.lower()=='.bin' and file.stat().st_size>262144:
        raise ValueError('BIN 超过 256 KB')
    return [str(ISP),'-c',str(cfg),'-o',op,'-f',str(file)]

class Rate:
    def __init__(self):
        self.samples=deque()
        self.total=0
        self.last=b''
    def put(self,t,n=1,data=b''):
        self.samples.append((t,n))
        self.total+=n
        self.last=data
        self.trim(t)
    def trim(self,t):
        while self.samples and self.samples[0][0]<=t-1:
            self.samples.popleft()
    def metrics(self,t):
        self.trim(t)
        a=self.samples
        if len(a)<2 or a[-1][0]==a[0][0]: return sum(n for _,n in a),None
        return sum(n for _,n in a),1000*(a[-1][0]-a[0][0])/(len(a)-1)

from xhub_link import Link

def isp_outcome(output,rc,op):
    import json
    entries=[]
    for line in output.decode('utf-8','replace').splitlines():
        if line.strip().startswith('{'):
            entries.append(json.loads(line))
    if not entries:
        return '无法确认 ISP 结果，请检查厂商输出'
    last=entries[-1]
    status=last.get('Status','')
    code=last.get('Code')
    if rc or any(e.get('Status')=='Fail' for e in entries) or code not in (0,None):
        return f"ISP 失败 ({code}) {last.get('Message',status)}"
    if status.lower() in ('success','succeed',op+' succeed',op+' success') and last.get('Device') in ('CH32V307RCT','CH32V307RCT6'):
        return op+' 成功'
    return '未确认完成，请复核 ISP 状态  '+str(last)
