import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from tool_core import *
import xhub_isp
import xhub_version as version

class App:
    def __init__(self,w):
        self.w=w
        self.base_title='Xhub-tool  '+version.V['tool']+'   /   目标硬件 V'+version.V['hardware']
        w.title(self.base_title)
        self.status_requested=False
        w.geometry('1080x720')
        w.minsize(930,640)
        w.configure(bg='#edf2f6')
        w.option_add('*Font','{Microsoft YaHei UI} 10')
        style=ttk.Style()
        style.theme_use('clam')
        style.configure('TButton',padding=(12,7),borderwidth=0,background='#e1e9f1')
        style.configure('Go.TButton',background='#00796c',foreground='white')
        style.map('Go.TButton',background=[('active','#005c51')])
        style.configure('Treeview',rowheight=30,font=('Consolas',11),borderwidth=0)
        style.configure('Treeview.Heading',padding=6,background='#eaf0f6',borderwidth=0)
        style.configure('TNotebook.Tab',padding=(24,8))
        top=tk.Frame(w,bg='#12283d',padx=20,pady=13);top.pack(fill='x')
        tk.Label(top,text='Xhub-tool',font=('Segoe UI',18,'bold'),fg='white',bg='#12283d').pack(side='left')
        tk.Label(top,text='    USB FS     /     CAN  500 kbit/s     /     RS485  115200  8N1',fg='#bdd5e7',bg='#12283d').pack(side='left')
        self.btn=ttk.Button(top,text='连接设备',style='Go.TButton',command=self.connect);self.btn.pack(side='right')
        self.status=tk.Label(top,text='未连接',fg='#79dfca',bg='#12283d',padx=12);self.status.pack(side='right')
        tabs=ttk.Notebook(w);tabs.pack(fill='both',expand=True,padx=16,pady=14)
        main=tk.Frame(tabs,bg='white',padx=14,pady=12);tabs.add(main,text='总线监视')
        fw=tk.Frame(tabs,bg='white',padx=30,pady=20);tabs.add(fw,text='固件烧录')
        self.link=None
        self.busy=False
        self.result=queue.Queue()
        self.cards=[]
        row=tk.Frame(main,bg='white');row.pack(fill='x')
        for i,title in enumerate(('CAN 接收  /  帧每秒','RS485 接收  /  B/s','CAN 累计  /  帧','RS485 累计  /  B')):
            row.columnconfigure(i,weight=1,uniform='a')
            f=tk.Frame(row,bg='#f0f6f8',padx=14,pady=6);f.grid(column=i,row=0,sticky='ew',padx=3)
            tk.Label(f,text=title,bg='#f0f6f8',fg='#486278').pack(anchor='w')
            v=tk.Label(f,text='0',bg='#f0f6f8',fg='#00796c',font=('Consolas',19,'bold'));v.pack(anchor='w');self.cards.append(v)
        def bar():
            f=tk.Frame(main,bg='white');f.pack(fill='x',pady=6);return f
        def label(f,text):
            tk.Label(f,text=text,bg='white',fg='#405972').pack(side='left',padx=4)
        f=bar();label(f,'CAN  •  最近 1 秒，按主机收包时间统计');self.health=tk.Label(f,bg='white',fg='#405972');self.health.pack(side='right')
        cols=('ID','类型','DLC','最新数据  HEX','频率 Hz','平均周期 ms','累计')
        self.table=ttk.Treeview(main,columns=cols,show='headings',height=6)
        for col,width in zip(cols,(110,85,50,250,90,110,80)):
            self.table.heading(col,text=col);self.table.column(col,width=width,anchor='center')
        area=tk.Frame(main);area.pack(fill='both',expand=True)
        scroll=ttk.Scrollbar(area,command=self.table.yview);scroll.pack(side='right',fill='y')
        self.table.configure(yscrollcommand=scroll.set);self.table.pack(in_=area,fill='both',expand=True)
        f=bar();label(f,'RS485 与命令回执  •  最近 300 行')
        ttk.Button(f,text='清空统计',command=self.clear).pack(side='right')
        ttk.Button(f,text='读取设备统计',command=lambda:self.submit(frame(7))).pack(side='right',padx=6)
        self.log=tk.Text(main,height=6,bg='#13283c',fg='#bde9e3',font=('Consolas',10),padx=10,pady=7,relief='flat',state='disabled')
        self.log.pack(fill='both',expand=True)
        f=bar()
        self.bus=ttk.Combobox(f,values=['CAN 标准帧','RS485'],state='readonly',width=13);self.bus.current(0);self.bus.pack(side='left')
        label(f,'ID (HEX)');self.ident=ttk.Entry(f,width=7);self.ident.insert(0,'321');self.ident.pack(side='left')
        label(f,'数据 (HEX)');self.data=ttk.Entry(f);self.data.pack(side='left',fill='x',expand=True,padx=5)
        ttk.Button(f,text='发送一次',style='Go.TButton',command=self.transmit).pack(side='right')
        self.bus.bind('<<ComboboxSelected>>',lambda e:self.ident.config(state='disabled' if self.bus.current() else 'normal'))
        self.firmware(fw)
        self.clear()
        w.protocol('WM_DELETE_WINDOW',self.close)
        self.loop()
    def clear(self):
        self.rates={};self.can=Rate();self.serial=Rate()
        self.table.delete(*self.table.get_children())
        self.log.config(state='normal');self.log.delete('1.0','end');self.log.config(state='disabled')
    def connect(self):
        if self.busy:return
        if self.link:
            self.link.stop.set();return
        self.status_requested=False
        self.clear();self.link=Link()
        self.thread=threading.Thread(target=self.link.worker,daemon=True);self.thread.start()
        self.btn.config(text='断开');self.status.config(text='握手中')
    def submit(self,p):
        if not self.link or not self.link.online: return messagebox.showinfo('Xhub-tool','请先连接 XHub-Core')
        try:self.link.send.put_nowait(p)
        except queue.Full:messagebox.showwarning('Xhub-tool','发送队列已满')
    def transmit(self):
        try:
            data=bytes.fromhex(self.data.get())
            self.submit(rs485_tx(data) if self.bus.current() else can_tx(int(self.ident.get(),16),data))
        except ValueError as e:messagebox.showerror('数据格式',str(e))
    def ingest(self,t,cmd,p,lines):
        if cmd==0x91 and describe(cmd,p).startswith('CAN RX'):
            flags,ident,dlc=struct.unpack('<BIB',p[:6])
            key=(ident,flags)
            if key not in self.rates:
                if len(self.rates)>=2048:
                    old=next(iter(self.rates));self.table.delete(str(old));del self.rates[old]
                self.rates[key]=Rate()
            self.rates[key].put(t,1,p);self.can.put(t)
        else:
            if cmd==0x90:self.serial.put(t,len(p))
            lines.append(f'{t:.3f}  '+describe(cmd,p))
    def refresh(self,t):
        for card,n in zip(self.cards,(self.can.metrics(t)[0],self.serial.metrics(t)[0],self.can.total,self.serial.total)):card.config(text=f'{n:,}')
        for key,r in self.rates.items():
            ident,flags=key
            hz,period=r.metrics(t)
            values=(f'0x{ident:03X}','EXT' if flags&1 else 'STD',r.last[5],'RTR' if flags&2 else r.last[6:].hex(' ').upper(),hz,'—' if period is None else f'{period:.2f}',r.total)
            if self.table.exists(str(key)):self.table.item(str(key),values=values)
            else:self.table.insert('','end',iid=str(key),values=values)
    def loop(self):
        if not self.result.empty():
            self.busy=False;self.fwstatus.config(text=self.result.get())
        if self.link:
            l=self.link;lines=deque(maxlen=300)
            for i in range(6000):
                try:self.ingest(*l.events.get_nowait(),lines)
                except queue.Empty:break
            if lines:
                self.log.config(state='normal');self.log.insert('end','\n'.join(lines)+'\n');self.log.delete('1.0','end-301lines');self.log.see('end');self.log.config(state='disabled')
            self.health.config(text=f'坏帧 {l.invalid}    主机丢弃 {l.drops}')
            if l.online:
                if not self.status_requested:
                    l.send.put_nowait(frame(2))
                    self.status_requested=True
                self.status.config(text='已连接')
                self.w.title(self.base_title+'   /   '+version.label(l.usb_revision,l.protocol))
            if not self.thread.is_alive() and l.events.empty():
                self.w.title(self.base_title)
                self.link=None;self.btn.config(text='连接设备');self.status.config(text='未连接')
                if l.error:messagebox.showerror('USB FS',l.error)
        self.refresh(time.perf_counter())
        self.w.after(150,self.loop)
    def close(self):
        if self.busy:return messagebox.showinfo('ISP','请等待 ISP 操作结束')
        if self.link:self.link.stop.set()
        self.w.destroy()
    def firmware(self,f):
        def note(s,big=False):
            tk.Label(f,text=s,bg='white',fg='#16364c',font=('Microsoft YaHei UI',15 if big else 10,'bold' if big else 'normal'),justify='left').pack(anchor='w',pady=6)
        note('CH32V307RCT6   /   USB ISP',True)
        note('1   断开监视连接，只保留一块目标板。按住 BOOT，重新上电后松开。确认 ISP 设备已枚举。')
        note('2   选取 BIN 或 HEX 镜像。程序自动识别双 USB 端口，核对芯片、内存和 UID。')
        note('3   写入会覆盖原程序并自动校验、复位。请保持供电，准备好可回退固件。')
        def choose(title,pat):
            row=tk.Frame(f,bg='white');row.pack(fill='x',pady=8)
            var=tk.StringVar()
            def pick():
                name=filedialog.askopenfilename(filetypes=[(title,pat)])
                if name:var.set(name)
            ttk.Button(row,text=title,command=pick,width=18).pack(side='left')
            ttk.Entry(row,textvariable=var).pack(side='left',fill='x',expand=True,padx=8)
            return var
        self.file=choose('选择固件','*.bin *.hex')
        note('请先退出其他烧录工具。使用 wchisp 直连，无需 INI。仅校验需在 BOOT 状态下使用。')
        row=tk.Frame(f,bg='white');row.pack(fill='x',pady=12)
        ttk.Button(row,text='仅校验',command=lambda:self.flash('verify')).pack(side='left')
        ttk.Button(row,text='写入固件…',style='Go.TButton',command=lambda:self.flash('flash')).pack(side='left',padx=10)
        self.fwstatus=tk.Label(f,text='等待选择文件',bg='white',fg='#00796c',wraplength=830,justify='left');self.fwstatus.pack(anchor='w')
    def flash(self,op):
        if self.busy or self.link:return messagebox.showinfo('ISP','请先断开连接并等待当前操作完成')
        try:
            path=Path(self.file.get()).resolve()
            sha=xhub_isp.digest(path)
            version.check_named_image(path,sha)
            uid=xhub_isp.inspect_target()
        except Exception as e:return messagebox.showerror('ISP',str(e))
        action='写入并覆盖原程序' if op=='flash' else '只读校验'
        if not messagebox.askyesno('确认 USB ISP',f'CH32V307RCT6   {uid}\n{action}\n{path}\nSHA256  {sha}\n\n确认继续？',default='no'):return
        self.busy=True;self.fwstatus.config(text='ISP 执行中，请勿断电…')
        def worker():
            try:self.result.put(xhub_isp.execute(path,sha,uid,op))
            except Exception as e:self.result.put(str(e))
        threading.Thread(target=worker).start()

if __name__=='__main__':
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    w=tk.Tk()
    if '--self-test' in sys.argv:
        w.withdraw()
        import libusb_package
        assert libusb_package.get_libusb1_backend() is not None
        a=App(w)
        assert version.V['tool'] in w.title()
        for i in range(100):a.ingest(i/100,0x91,bytes.fromhex('00 21 03 00 00 01 04'),[])
        a.ingest(.5,0x90,b'1234',[])
        a.refresh(.999);w.update_idletasks()
        assert a.table.item(str((801,0)))['values'][4]==100 and a.serial.total==4
        w.destroy()
    else:
        App(w);w.mainloop()
