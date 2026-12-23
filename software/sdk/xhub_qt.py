"""Xhub-tool • Qt 6. One USB owner; screen refresh is decoupled from packet capture."""
import csv
from xhub_can import Capture, frame_bits, match_filter
from PySide6.QtWidgets import QDialog, QGridLayout
import struct
import codecs
import sys
import time
import queue
import threading
from collections import deque, OrderedDict
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QAbstractTableModel, QModelIndex, QSize, QByteArray
from PySide6.QtGui import QColor, QIcon, QPixmap, QFont
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton, QFrame, QHBoxLayout,
    QVBoxLayout, QComboBox, QLineEdit, QSpinBox, QTableView, QHeaderView, QStackedWidget,
    QButtonGroup, QFileDialog, QMessageBox, QAbstractItemView, QCheckBox)
from xhub_config import CAN_RATES, SERIAL_RATES, FORMATS, config_packet, config_reply
from xhub_link import Link
from xhub_sdk import parse_event, periodic_packet
import secrets
from xhub_probe import frame, can_tx, rs485_tx
from xhub_modbus import Decoder, encode, describe
import xhub_isp as isp
import xhub_version as version

clock=time.perf_counter
_FOREGROUND=Qt.ForegroundRole
_TABLE_ROLES=(Qt.DisplayRole,Qt.ToolTipRole,_FOREGROUND)
def label(s,kind=''):
    w=QLabel(s)
    w.setObjectName(kind)
    return w

def btn(s,callback=None,kind=''):
    b=QPushButton(s)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    if callback:b.clicked.connect(callback)
    return b

def combo(items):
    c=QComboBox()
    c.addItems(list(items))
    return c

def row(*items):
    lay=QHBoxLayout()
    lay.setSpacing(9)
    for item in items:
        if item is None:lay.addStretch()
        else:lay.addWidget(item)
    return lay

def panel(pad=16):
    w=QFrame()
    w.setObjectName('panel')
    l=QVBoxLayout(w)
    l.setContentsMargins(pad,pad,pad,pad)
    l.setSpacing(12)
    return w,l

def icon(path,color='#92bfff'):
    pic=QPixmap(48,48)
    pic.fill(Qt.transparent)
    painter=QPainter(pic)
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path stroke="{color}" stroke-width="1.8" fill="none" stroke-linejoin="round" stroke-linecap="round" d="{path}"/></svg>'
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    pic.setDevicePixelRatio(2)
    return QIcon(pic)

class Rows(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.head=[]
        self.rows=[]
    def replace(self,head,rows,keys=None):
        if keys is not None and keys==getattr(self,'keys',None) and head==self.head:
            old,self.rows=self.rows,rows
            if rows!=old:
                first=next(i for i,r in enumerate(rows) if r!=old[i])
                last=next(i for i in range(len(rows)-1,-1,-1) if rows[i]!=old[i])
                self.dataChanged.emit(self.index(first,0),self.index(last,len(head)-1))
            return
        self.keys=keys
        self.beginResetModel()
        self.head,self.rows=head,rows
        self.endResetModel()
    def rowCount(self,parent=QModelIndex()):return len(self.rows)
    def columnCount(self,parent=QModelIndex()):return len(self.head)
    def data(self,i,role=Qt.DisplayRole):
        if role not in _TABLE_ROLES or not i.isValid():return
        col=i.column()
        if role==_FOREGROUND:
            if col==1:return QColor('#32b89c' if self.rows[i.row()][1]=='RX' else '#539bf5')
            return
        return self.rows[i.row()][col]
    def headerData(self,i,orient,role=Qt.DisplayRole):
        if role==Qt.DisplayRole and orient==Qt.Horizontal:return self.head[i]

class Bus(QWidget):
    def __init__(self,app,can):
        super().__init__()
        self.app=app
        self.jobs=[]
        self.plan=[('','',1000)]*8
        self.capture=None
        self.actual_rate=0
        self.can=can
        self.utf8=codecs.getincrementaldecoder("utf-8")("replace")
        self.name='can' if can else 'rs485'
        self.rates=CAN_RATES if can else SERIAL_RATES
        self.pending=deque()
        self.decoder=Decoder()
        self.timer=QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.send)
        root=QVBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        root.setSpacing(14)
        self.rate=combo([f'{n//1000} kbit/s' if can else str(n) for n in self.rates])
        self.rate.setCurrentIndex(self.rates.index(500000 if can else 115200))
        self.fmt=combo(FORMATS)
        self.apply=btn('应用配置',lambda:app.configure(self))
        self.actual=label('未读取','muted')
        top=row(label('CAN' if can else 'RS485','title'),self.actual,None,label('波特率','muted'),self.rate)
        if not can:top.addWidget(self.fmt)
        top.addWidget(self.apply)
        if can:
            self.load=label('负载估算  —','muted')
            self.load.setToolTip('近 1 秒收帧与发送入队，含位填充与帧间隔，不包含错误帧和重发')
            top.insertWidget(2,self.load)
        root.addLayout(top)
        w,l=panel()
        root.addWidget(w,1)
        self.mode=combo(['按 ID 汇总','逐帧记录'] if can else ['HEX','UTF-8','Modbus RTU','Modbus ASCII'])
        self.filter=QLineEdit()
        self.filter.setPlaceholderText('筛选 ID / 数据' if can else '筛选报文 / 字段')
        if can:
            self.filter.setPlaceholderText('ID:123,200-2FF  RX')
            self.filter.setToolTip('空格组合方向 RX / TX、精确 ID 或范围、数据。示例 RX ID:123,200-2FF AA BB')
        self.filter.setClearButtonEnabled(True)
        self.filter.setMaximumWidth(205)
        self.pause=btn('暂停显示',self.freeze)
        self.pause.setCheckable(True)
        self.empty=label('等待 CAN 报文' if can else '等待 RS485 数据','muted')
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        monitor=row(label('报文监视','section'),self.mode,self.filter,None,self.pause,btn('清空',self.clear),btn('导出 CSV',self.export))
        if can:
            self.log_button=btn('持续记录',self.toggle_log)
            self.log_button.setToolTip('保存所有 CAN 收发记录，不受筛选和暂停显示影响')
            monitor.addWidget(self.log_button)
        l.addLayout(monitor)
        self.table=QTableView()
        self.model=Rows()
        self.table.setModel(self.model)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.setFont(QFont('Consolas',10))
        self.table.doubleClicked.connect(self.copy_row)
        self.empty.setParent(self.table.viewport())
        l.addWidget(self.table,1)
        self.metrics=label('','muted')
        self.metrics.setMinimumHeight(20)
        l.addLayout(row(self.metrics,None,label('双击报文查看详情','muted')))
        w,l=panel()
        root.addWidget(w)
        self.repeat=btn('启动周期',self.cycle)
        self.interval=QSpinBox()
        self.interval.setRange(10,60000)
        self.interval.setValue(1000)
        self.interval.setSuffix(' ms')
        self.note=label('','muted')
        self.note.setMaximumWidth(390)
        controls=row(label('发送','section'),self.note,None,label('周期','muted'),self.interval,self.repeat)
        if can:
            self.multi=btn('多 ID 周期',self.edit_tasks)
            controls.addWidget(self.multi)
            self.hardware=btn('硬件周期',self.hardware_dialog)
            self.hardware.setEnabled(False)
            self.hardware.setToolTip('单 ID · 板载定时器')
            self.hw_reply=None
            controls.addWidget(self.hardware)
        l.addLayout(controls)
        self.quick=QWidget()
        self.station=QSpinBox()
        self.station.setRange(1,247)
        self.fn=combo(['03  读保持寄存器','04  读输入寄存器'])
        self.addr=QSpinBox()
        self.addr.setRange(0,65535)
        self.qty=QSpinBox()
        self.qty.setRange(1,125)
        quick=row(label('站号','muted'),self.station,self.fn,label('起始地址','muted'),self.addr,label('数量','muted'),self.qty,None,btn('填入报文',self.fill))
        quick.setContentsMargins(0,0,0,0)
        self.quick.setLayout(quick)
        l.addWidget(self.quick)
        self.payload=QLineEdit()
        self.payload.setFont(QFont('Consolas',10))
        self.ident=QLineEdit('123')
        self.ident.setFixedWidth(82)
        self.dlc=label('DLC 0','muted')
        self.auto=QCheckBox('自动校验')
        self.auto.setChecked(True)
        line=row()
        if can:
            for item in [label('标准帧 ID','muted'),label('0x'),self.ident,self.dlc]:line.addWidget(item)
        else:
            line.addWidget(self.auto)
        line.addWidget(self.payload,1)
        self.once=btn('发送一次',self.send,'primary')
        line.addWidget(self.once)
        l.addLayout(line)
        self.mode.currentIndexChanged.connect(self.switch)
        self.payload.textChanged.connect(self.preview)
        self.filter.textChanged.connect(self.dirty_view)
        self.mode.setToolTip('切换串口解析模式会清空当前串口记录' if not can else '按方向、ID 和帧类型统计。汇总使用近 0.5 秒的主机时间均值，低频使用最近间隔。逐帧显示相邻间隔。')
        self.clear()
        self.switch()
        self.enable(False)

    def hardware_dialog(self):
        if self.timer.isActive() or self.pending or self.app.waiting:
            self.note.setText('请先停止软件周期并等待回执')
            return
        link=self.app.link
        if not link or link.usb_revision not in ('010d','0120') or not self.actual_rate:return
        dialog=QDialog(self)
        dialog.setWindowTitle('CAN · 硬件周期')
        dialog.setMinimumWidth(490)
        layout=QVBoxLayout(dialog)
        layout.addWidget(label('板载定时器  ·  单个标准数据帧','section'))
        grid=QGridLayout()
        ident=QLineEdit(self.ident.text())
        data=QLineEdit(self.payload.text())
        interval=QSpinBox()
        interval.setRange(max(200,(150000000+self.actual_rate-1)//self.actual_rate),60000)
        interval.setValue(1000)
        interval.setSuffix(' µs')
        frequency=label('','muted')
        def refresh():
            frequency.setText(f'{1000000/interval.value():.2f} Hz')
        interval.valueChanged.connect(refresh)
        refresh()
        for i,(name,field) in enumerate([('标准 ID (HEX)',ident),('数据 (HEX)',data),('周期',interval)]):
            grid.addWidget(label(name,'muted'),i,0)
            grid.addWidget(field,i,1)
        grid.addWidget(frequency,2,2)
        layout.addLayout(grid)
        state=label('尚未启动','muted')
        counts=label('完成 0    跳过 0','muted')
        layout.addWidget(state)
        layout.addWidget(counts)
        layout.addWidget(label('每 100 ms 续期，500 ms 未续期自动停止。关闭窗口请求停止。','muted'))
        timer=QTimer(dialog)
        timer.setInterval(100)
        token=0
        pending=0
        deadline=0.
        def reset(message):
            nonlocal token,pending
            token=pending=0
            timer.stop()
            start.setEnabled(True)
            update.setEnabled(False)
            stop.setEnabled(False)
            state.setText(message)
        def issue(op):
            nonlocal pending,token,deadline
            if op!=4 and pending:return
            if op!=1 and not token:return
            try:
                if self.app.link is not link or not link.online or link.stop.is_set():
                    raise RuntimeError('连接已断开')
                tag=(secrets.randbits(32) or 1) if op==1 else token
                args={}
                if op in (1,2):
                    args=dict(arbitration_id=int(ident.text(),16),data=bytes.fromhex(data.text()),period_us=interval.value())
                packet=periodic_packet(op,tag,**args)
                link.send.put_nowait((clock()+.1,packet))
            except ValueError:
                state.setText('请检查 ID 和 0～8 字节十六进制数据')
                return
            except (RuntimeError,queue.Full):
                reset('无法发送，已中断续期，等待板端超时停发')
                return
            token=tag
            pending=op
            deadline=clock()+.30
            start.setEnabled(False)
            stop.setEnabled(op!=4)
            if op in (1,4):update.setEnabled(False)
            if op!=3:state.setText('等待板端回执…')
            if not timer.isActive():timer.start()
        def response(r):
            nonlocal pending
            if not pending or r.op!=pending:return
            if r.status:
                reset({1:'参数无效，请检查周期与波特率',2:'总线忙，请稍后重试',3:'任务已结束或会话不匹配'}[r.status])
                return
            if r.token!=token:return
            pending=0
            counts.setText(f'提交 {r.submitted}    完成 {r.completed}    跳过 {r.skipped}    在途 {int(r.pending)}')
            if not r.active:
                reset('已停发，最后一帧可能仍在总线上' if r.pending else '已停止')
                return
            update.setEnabled(True)
            state.setText(f'运行中    {r.period_us} µs    {1000000/r.period_us:.2f} Hz')
        def tick():
            if self.app.link is not link or not link.online:
                reset('设备已断开，已中断续期')
                dialog.reject()
            elif pending:
                if clock()>deadline:reset('回执超时，已中断续期，等待板端停发')
            elif token:issue(3)
        start=btn('启动',lambda:issue(1))
        update=btn('应用更新',lambda:issue(2))
        stop=btn('停止',lambda:issue(4))
        for button in (start,update,stop):button.setAutoDefault(False)
        layout.addLayout(row(start,update,None,stop))
        reset('尚未启动')
        timer.timeout.connect(tick)
        self.hw_reply=response
        try:dialog.exec()
        finally:
            if token and pending!=4:issue(4)
            timer.stop()
            self.hw_reply=None
            dialog.deleteLater()



    def edit_tasks(self):
        if self.jobs:
            self.stop()
            return
        dialog=QDialog(self)
        dialog.setWindowTitle('多 ID 周期发送')
        dialog.resize(670,440)
        layout=QVBoxLayout(dialog)
        layout.addWidget(label('标准数据帧  ·  每行一个任务，留空 ID 跳过该行','section'))
        grid=QGridLayout()
        for j,title in enumerate(('标准 ID (HEX)','数据 (HEX)  ·  0 至 8 字节','周期 (ms)')):
            grid.addWidget(label(title,'muted'),0,j)
        fields=[]
        for n in range(8):
            ident,data,period=self.plan[n]
            a,b=QLineEdit(ident),QLineEdit(data)
            a.setMaximumWidth(112)
            b.setFont(QFont('Consolas',10))
            c=QSpinBox()
            c.setRange(10,60000)
            c.setValue(period)
            fields.append((a,b,c))
            for j,item in enumerate((a,b,c)):grid.addWidget(item,n+1,j)
        grid.setColumnStretch(1,1)
        layout.addLayout(grid)
        hint=label('停止后可再次编辑，切换页面或断开设备会停止发送。','muted')
        layout.addWidget(hint)
        def accept():
            plan=[(a.text().strip(),b.text().strip(),c.value()) for a,b,c in fields]
            jobs=[]
            for n,(ident,text,period) in enumerate(plan,1):
                if not ident and not text:continue
                try:
                    i=int(ident,16)
                    data=bytes.fromhex(text)
                    packet=can_tx(i,data)
                except ValueError:
                    hint.setText(f'第 {n} 行有误，请使用 000 至 7FF 的 ID 和最多 8 字节 HEX 数据')
                    return
                jobs.append((packet,i,data,period/1000))
            if not jobs:
                hint.setText('请至少填写一个 ID')
                return
            if not self.once.isEnabled() or self.pending or not self.app.connected:
                hint.setText('请检查连接并等待上一条回执')
                return
            self.plan=plan
            dialog.accept()
            self.start_jobs(jobs)
        launch=btn('启动发送',accept,'primary')
        cancel=btn('取消',dialog.reject)
        for item in (launch,cancel):item.setAutoDefault(False)
        layout.addLayout(row(None,cancel,launch))
        dialog.exec()
        dialog.deleteLater()

    def start_jobs(self,jobs):
        now=clock()
        self.jobs=[[now,*job] for job in jobs]
        for item in (self.ident,self.payload,self.once,self.interval,self.repeat,self.mode):
            item.setEnabled(False)
        self.multi.setText(f'停止多 ID  ·  {len(jobs)}')
        self.timer.start(2)
        self.send()

    def send_due(self):
        now=clock()
        due=[]
        for job in self.jobs:
            when,packet,i,data,period=job
            if now<when:continue
            missed=int((now-when)/period)
            self.skipped+=missed
            job[0]=when+(missed+1)*period
            due.append((packet,i,data))
        if not due:return
        self.app.enqueue(b''.join(packet for packet,_,_ in due))
        self.pending.extend((now,i,data,0) for _,i,data in due)

    def toggle_log(self):
        if self.capture:
            self.finish_log()
            return
        name=time.strftime('Xhub-CAN-%Y%m%d-%H%M%S.csv')
        path,_=QFileDialog.getSaveFileName(self,'持续记录到新文件',name,'CSV (*.csv)',options=QFileDialog.DontConfirmOverwrite)
        if not path or not self.app.connected:return
        try:self.capture=Capture(path)
        except FileExistsError:
            QMessageBox.warning(self,'无法开始记录','文件已存在，请使用新文件名。')
            return
        except OSError as e:
            QMessageBox.warning(self,'无法开始记录',str(e))
            return
        self.log_button.setText('停止记录')
        self.log_button.setToolTip(path)

    def finish_log(self):
        log,self.capture=self.capture,None
        if log is None:return
        log.close()
        self.log_button.setText('持续记录')
        self.log_button.setToolTip('保存所有 CAN 收发记录，不受筛选和暂停显示影响')
        if log.error:QMessageBox.warning(self,'记录中断',log.error)
        else:self.note.setText(f'已保存 {log.count} 条记录')


    def fill(self):
        if self.addr.value()+self.qty.value()>65536:
            self.note.setText('寄存器范围越界')
            return
        self.auto.setChecked(True)
        self.payload.setText(struct.pack('>BBHH',self.station.value(),3+self.fn.currentIndex(),self.addr.value(),self.qty.value()).hex(' ').upper())
        self.note.setText('已填入读请求，发送时生成校验')

    def dirty_view(self):
        self.dirty=True

    def switch(self):
        self.stop()
        self.quick.setVisible(not self.can and self.mode.currentIndex()>=2)
        if not self.can:
            self.decoder=Decoder(self.mode.currentIndex()==3)
            self.auto.setVisible(self.mode.currentIndex()>=2)
            self.payload.clear()
            self.clear()
        self.payload.setPlaceholderText('HEX 数据，最多 8 字节' if self.can else
            ['HEX 字节，最多 256 字节','输入 UTF-8 文本','例  01 03 00 00 00 02  ·  HEX','例  01 03 00 00 00 02  ·  HEX 转 ASCII'][self.mode.currentIndex()])
        self.dirty=True
        self.pause.setChecked(False)
        self.freeze()
        self.refresh(clock())

    def clear(self):
        self.history=deque(maxlen=5000)
        self.latest=OrderedDict()
        self.next_expiry=float("inf")
        self.arrivals=deque()
        self.load_window=deque()
        self.load_bits=0
        self.total=self.tx=self.rejected=self.bytes=self.skipped=0
        self.start=clock()
        self.last_rx=None
        self.decoder.buf.clear()
        self.utf8.reset()
        self.dirty=True
        self.pause.setChecked(False)
        self.freeze()

    def freeze(self):
        self.pause.setText('继续显示' if self.pause.isChecked() else '暂停显示')
        self.dirty=True

    def enable(self,online):
        if not online:
            self.stop()
            self.pending.clear()
        self.once.setEnabled(online)
        self.repeat.setEnabled(online)
        if self.can:
            self.hardware.setEnabled(bool(online and self.app.link and self.app.link.usb_revision in ('010d','0120')))
            self.multi.setEnabled(online)
            self.log_button.setEnabled(online or bool(self.capture))
        self.apply.setEnabled(online and self.app.supported)
        self.rate.setEnabled(self.apply.isEnabled())
        self.fmt.setEnabled(self.apply.isEnabled())

    def preview(self):
        try:n=len(bytes.fromhex(self.payload.text()))
        except ValueError:n=-1
        self.dlc.setText(f'DLC {n}' if 0<=n<=8 else 'DLC —')

    def build(self):
        text=self.payload.text()
        if self.can:
            ident=int(self.ident.text(),16)
            data=bytes.fromhex(text)
            return can_tx(ident,data),ident,data
        mode=self.mode.currentIndex()
        data=text.encode() if mode==1 else bytes.fromhex(text)
        if mode>=2 and self.auto.isChecked():data=encode(data,mode==3)
        return rs485_tx(data),None,data

    def cycle(self):
        if self.timer.isActive():self.stop();return
        try:self.scheduled=self.build()
        except ValueError as e:self.note.setText(str(e));return
        if self.can:self.multi.setEnabled(False)
        self.timer.start(self.interval.value())
        self.repeat.setText('停止周期')
        for w in [self.payload,self.interval,self.ident,self.auto,self.quick,self.mode,self.once]:w.setEnabled(False)
        self.send()

    def stop(self):
        self.timer.stop()
        if self.jobs:
            self.jobs=[]
            self.repeat.setEnabled(True)
        if self.can:self.multi.setEnabled(self.repeat.isEnabled())
        self.repeat.setText('启动周期')
        for w in [self.payload,self.interval,self.ident,self.auto,self.quick,self.mode]:w.setEnabled(True)
        self.once.setEnabled(self.repeat.isEnabled())

    def send(self):
        try:
            if self.jobs and all(job[0]>clock() for job in self.jobs):return
            if self.pending and self.timer.isActive():
                # The regular GUI poll may be slower than a transmit period.
                # Drain already-arrived ACKs in order, never queue a burst to catch up.
                self.app.drain_events()
                if not self.timer.isActive():return
                if self.pending:
                    if clock()-self.pending[0][0]>1:
                        self.stop()
                        self.note.setText('回执超时，请重新连接')
                    else:
                        if self.jobs:
                            now=clock()
                            for job in self.jobs:
                                if now>=job[0]:
                                    skipped=int((now-job[0])/job[4])+1
                                    self.skipped+=skipped
                                    job[0]+=skipped*job[4]
                        else:self.skipped+=1
                    return
            if self.pending:raise ValueError('等待设备回执')
            if self.jobs:return self.send_due()
            packet,i,data=self.scheduled if self.timer.isActive() else self.build()
            self.app.enqueue(packet)
            self.pending.append((clock(),i,data,self.mode.currentIndex()))
            self.note.setText('等待设备回执')
        except (ValueError,RuntimeError,queue.Full) as e:
            self.note.setText(str(e) or '发送队列已满')
            self.stop()

    def ack(self,t,ok):
        if not self.pending:return
        _,i,data,mode=self.pending.popleft()
        if not ok:
            self.rejected+=1
            self.note.setText('设备拒绝入队，检查接口和总线')
            self.stop()
            return
        self.tx+=1
        self.note.setText('已入队  ·  未确认对端接收')
        if self.can:self.record_can(t,'TX',i,data,len(data),'标准')
        else:
            info=data.decode(errors='replace') if mode==1 else ''
            if mode>=2:
                info='  '.join(s for _,s in Decoder(mode==3).feed(data,True))
            self.record_serial(t,'TX',data,info)

    def record_can(self,t,d,i,data,dlc,kind):
        key=(d,i,kind)
        if d=='RX':
            self.total+=1
            self.arrivals.append((t,1))
        prev=self.latest.get(key)
        dt=t-prev[0] if prev else 0
        count=prev[1]+1 if prev else 1
        f=f'{1/dt:.1f}' if dt>0 else '—'
        ms=f'{dt*1000:.2f}' if dt>0 else '—'
        r=(f'{max(t-self.start,0):.4f}',d,f'{i:03X}',kind,str(dlc),data.hex(' ').upper(),ms,f,str(count))
        samples=prev[3] if prev else deque(maxlen=1025)
        if prev and dt<0:
            samples.clear()
        samples.append(t)
        while len(samples)>2 and samples[0]<t-.5:
            samples.popleft()
        self.latest[key]=[t,count,r,samples,t+max(2,3*dt),None]
        if len(self.latest)>5000:self.latest.popitem(last=False)
        self.history.append(r)
        bits=frame_bits(i,data,dlc,kind.startswith('扩展'),kind.endswith('远程'))
        self.load_window.append((t,bits))
        self.load_bits+=bits
        if self.capture:self.capture.push(t,r)
        self.dirty=True

    def summary_rows(self,now):
        self.next_expiry=float("inf")
        rows=[]
        for entry in self.latest.values():
            ts,_,raw,samples,expires,cached=entry
            if now>=expires:
                if cached is None or cached[7]!='0.0':
                    entry[5]=(*raw[:7],'0.0',raw[8])
            else:
                if expires<self.next_expiry:self.next_expiry=expires
                if cached is None and len(samples)<=2:
                    entry[5]=raw
                elif cached is None:
                    span=ts-samples[0]
                    if span>0:
                        period=span/(len(samples)-1)
                        entry[5]=(*raw[:6],f'{period*1000:.2f}',f'{1/period:.1f}',raw[8])
                    else:
                        entry[5]=(*raw[:6],'—','—',raw[8])
            rows.append(entry[5])
        return rows

    def record_serial(self,t,d,data,info):
        self.history.append((f'{max(t-self.start,0):.4f}',d,str(len(data)),data.hex(' ').upper(),info))
        if d=='RX':self.total+=1
        self.dirty=True

    def receive(self,t,data):
        self.last_rx=t
        self.bytes+=len(data)
        self.arrivals.append((t,len(data)))
        mode=self.mode.currentIndex()
        if mode<2:
            self.record_serial(t,'RX',data,self.utf8.decode(data) if mode else '')
        else:
            for raw,info in self.decoder.feed(data):self.record_serial(t,'RX',raw,info)

    def refresh(self,t):
        if self.pending and t-self.pending[0][0]>1:
            self.stop()
            self.note.setText('回执超时，请重新连接')
        if not self.can and self.decoder.buf and self.last_rx and t-self.last_rx>max(.1,800/self.rates[self.rate.currentIndex()]):
            for raw,info in self.decoder.feed(b'',True):self.record_serial(self.last_rx,'RX',raw,info)
        while self.arrivals and self.arrivals[0][0]<t-1:self.arrivals.popleft()
        if self.can:
            while self.load_window and self.load_window[0][0]<t-1:
                self.load_bits-=self.load_window.popleft()[1]
            self.load.setText(f'负载估算  {self.load_bits*100/self.actual_rate:.1f}%' if self.actual_rate else '负载估算  —')
            if self.capture:
                if self.capture.error:self.finish_log()
                else:self.log_button.setText(f'停止记录  {self.capture.count}')
        speed=len(self.arrivals) if self.can else sum(n for _,n in self.arrivals)
        rate=f'{speed} 帧/s' if self.can else f'{speed} B/s    ·    {self.bytes} B'
        self.metrics.setText(f'RX  {self.total}    ·    {rate}    |    TX 入队  {self.tx}    ·    拒绝  {self.rejected}    ·    跳过周期  {self.skipped}')
        if self.can and not self.mode.currentIndex() and t>=self.next_expiry:
            self.dirty=True
        if not self.dirty or self.pause.isChecked():return
        self.dirty=False
        summary=self.can and not self.mode.currentIndex()
        rows=self.summary_rows(t) if summary else list(self.history)
        query=self.filter.text().strip().upper()
        invalid=''
        if query and self.can:
            try:rows=list(filter(match_filter(query),rows))
            except ValueError as exc:
                invalid=str(exc)
                rows=[]
        elif query:rows=[r for r in rows if query in ' '.join(r[2:]).upper()]
        head=['时间 / s','方向','ID (HEX)','类型','DLC','数据 (HEX)','周期 ms','Hz','累计'] if self.can else ['时间 / s','方向','字节','原始数据 (HEX)','解析 / 文本']
        scroll=self.table.verticalScrollBar()
        follow=scroll.value()==scroll.maximum()
        pos=scroll.value()
        resize=not self.model.head
        keys=(list(self.latest) if not query else [r[1:4] for r in rows]) if summary else None
        self.model.replace(head,rows,keys)
        if resize:
            hdr=self.table.horizontalHeader()
            for j,width in enumerate([96,56,96,98,52,220,88,80,76] if self.can else [100,60,62,300,340]):
                hdr.resizeSection(j,width)
            hdr.setSectionResizeMode(5 if self.can else 4,QHeaderView.Stretch)
        if follow and not summary:self.table.scrollToBottom()
        else:scroll.setValue(pos)
        self.empty.setText((invalid or '没有匹配的记录') if query else ('等待 CAN 报文' if self.can else '等待 RS485 数据'))
        self.empty.setVisible(not rows)
        self.empty.setGeometry(self.table.viewport().rect())

    def copy_row(self,i):
        r=self.model.rows[i.row()]
        box=QMessageBox(self)
        box.setWindowTitle('报文详情')
        box.setTextFormat(Qt.PlainText)
        box.setText('\n'.join(f'{k}    {v}' for k,v in zip(self.model.head,r)))
        box.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.exec()

    def export(self):
        path,_=QFileDialog.getSaveFileName(self,'导出当前视图',self.name+'.csv','CSV (*.csv)')
        if path:
            try:
                with open(path,'w',encoding='utf-8-sig',newline='') as f:
                    writer=csv.writer(f)
                    writer.writerow(self.model.head)
                    for r in self.model.rows:
                        writer.writerow(["'"+s if s.lstrip().startswith(('=','+','-','@')) else s for s in r])
            except OSError as e:QMessageBox.warning(self,'保存失败',str(e))

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Xhub-tool '+version.V['tool'])
        self.resize(1340,840)
        self.setMinimumSize(1120,680)
        self.link=None
        self.supported=False
        self.waiting=0
        self.job=None
        self.results=queue.Queue()
        self.dark=True
        base=QWidget()
        self.setCentralWidget(base)
        shell=QHBoxLayout(base)
        shell.setContentsMargins(0,0,0,0)
        shell.setSpacing(0)
        rail=QFrame()
        rail.setObjectName('rail')
        rail.setFixedWidth(176)
        shell.addWidget(rail)
        nav=QVBoxLayout(rail)
        nav.setContentsMargins(12,25,12,20)
        nav.setSpacing(7)
        logo=label('  XHub','brand')
        nav.addWidget(logo)
        nav.addSpacing(20)
        self.group=QButtonGroup(self)
        self.pages=QStackedWidget()
        self.can=Bus(self,True)
        self.rs=Bus(self,False)
        self.buses=[self.can,self.rs]
        paths=['M3 5h5v5H3z M16 14h5v5h-5z M5 10v6h11 M8 7h11v7',
               'M2 12h4V5h5v14h5v-7h6','M5 5h14v14H5z M9 2v3 M15 2v3 M9 19v3 M15 19v3 M2 9h3 M2 15h3 M19 9h3 M19 15h3 M9 9h6v6H9z']
        self.setWindowIcon(icon(paths[0]))
        for i,(name,page) in enumerate(zip(['CAN','RS485','固件'],[*self.buses,self.firmware()])):
            b=btn('   '+name,None,'nav')
            b.setIcon(icon(paths[i]))
            b.setIconSize(QSize(20,20))
            b.setCheckable(True)
            self.group.addButton(b,i)
            nav.addWidget(b)
            self.pages.addWidget(page)
        self.group.button(0).setChecked(True)
        self.group.idClicked.connect(self.navigate)
        nav.addStretch()
        self.theme=btn('浅色模式',self.change_theme,'nav')
        self.theme.setIcon(icon('M12 5a7 7 0 1 0 7 7 7 7 0 0 1-7-7Z'))
        nav.addWidget(self.theme)
        nav.addWidget(label('   Xhub-tool   '+version.V['tool'],'muted'))
        main=QVBoxLayout()
        main.setContentsMargins(22,18,22,12)
        main.setSpacing(16)
        shell.addLayout(main,1)
        w,l=panel(12)
        self.status=label('●   未连接','muted')
        self.details=label('XHub-Core   /   USB FS','muted')
        self.toggle=btn('连接设备',self.connect_device,'primary')
        l.addLayout(row(self.status,self.details,None,self.toggle))
        self.runtime_bar=w
        main.addWidget(w)
        main.addWidget(self.pages,1)
        self.feedback=label('选择连接设备后开始监听','muted')
        self.feedback.setMaximumWidth(675)
        self.drops=label('','muted')
        main.addLayout(row(self.feedback,None,self.drops))
        self.style_ui()
        self.tick=QTimer(self)
        self.tick.timeout.connect(self.poll)
        self.tick.start(20)
        self.last=0
        self.next_stats=0
        self.rx_info=label("","muted")
        self.can.layout().insertWidget(1,self.rx_info)
        self.queue_info=label("","muted")
        self.can.layout().insertWidget(1,self.queue_info)
        self.queue_info.hide()
        self.rx_info.hide()
        self.errors=''

    def navigate(self,i):
        for b in self.buses:b.stop()
        self.group.button(i).setChecked(True)
        self.errors=""
        self.pages.setCurrentIndex(i)
        self.runtime_bar.setVisible(i!=2)
        self.drops.setVisible(i!=2)
        self.feedback.setVisible(i!=2)
        if i<2:self.buses[i].dirty=True
        elif not self.job:self.scan_boot()

    def change_theme(self):
        self.dark=not self.dark
        self.theme.setText('浅色模式' if self.dark else '深色模式')
        self.style_ui()

    def style_ui(self):
        bg,side,card,field,stroke,fg,sub,active,hover,accent=(
            ('#16191f','#1b1f26','#20252e','#191d24','#353d49','#edf2fc','#a3afc1','#253e5b','#303b4b','#4f9cf9')
            if self.dark else ('#f2f4f8','#f8f9fc','#ffffff','#f5f7fa','#dce2ea','#192637','#556577','#dfedfe','#ebf1fa','#266ac6'))
        self.setStyleSheet(f"""
        QWidget {{color:{fg};font-family:'Microsoft YaHei UI';font-size:13px;}}
        QDialog,QMainWindow,QStackedWidget {{background:{bg};}}
        QFrame#rail {{background:{side};border-right:1px solid {stroke};}}
        QFrame#panel {{background:{card};border:1px solid {stroke};border-radius:10px;}}
        QLabel#muted {{color:{sub};}}
        QLabel#title,QLabel#brand {{font-size:23px;font-weight:650;}}
        QLabel#brand {{color:{accent};}}
        QLabel#section {{font-weight:600;font-size:16px;}}
        QPushButton,QComboBox,QLineEdit,QSpinBox {{background:{field};border:1px solid {stroke};border-radius:6px;min-height:32px;padding:0 11px;}}
        QLineEdit,QSpinBox {{selection-background-color:#346aa6;}}
        QLineEdit:focus,QComboBox:focus {{border-color:{accent};}}
        QComboBox QAbstractItemView {{background:{card};color:{fg};selection-background-color:{active};}}
        QPushButton:hover,QComboBox:hover {{background:{hover};}}
        QPushButton#nav {{background:transparent;border:0;text-align:left;min-height:42px;font-size:14px;}}
        QPushButton#nav:hover {{background:{hover};}}
        QPushButton#nav:checked,QPushButton:checked {{background:{active};border-left:3px solid {accent};color:{fg};}}
        QPushButton#primary {{background:{accent};color:{'#091b30' if self.dark else 'white'};border:none;font-weight:600;padding:0 20px;}}
        QPushButton#primary:hover {{background:#71adf7;}}
        QPushButton:disabled,QPushButton#primary:disabled,QLineEdit:disabled,QComboBox:disabled,QSpinBox:disabled {{background:{side};color:{sub};}}
        QTableView {{background:{field};alternate-background-color:{side};border:1px solid {stroke};border-radius:6px;selection-background-color:{active};selection-color:{fg};font-family:Consolas,'Microsoft YaHei UI';font-size:14px;}}
        QHeaderView::section {{background:{hover};padding:8px 2px;color:{sub};border:none;}}
        QTableCornerButton::section,QDialog {{background:{card};}}
        QToolTip {{background:{card};color:{fg};border:1px solid {stroke};}}
        """)

    def firmware(self):
        page=QWidget()
        root=QVBoxLayout(page)
        root.setContentsMargins(0,0,0,0)
        root.addWidget(label('固件','title'))
        root.addSpacing(14)
        w,l=panel(22)
        root.addWidget(w)
        l.addWidget(label('1    选择 BOOT 设备','section'))
        l.addWidget(label('按住 BOOT 重新上电后松开，再刷新列表。这里只列出兼容的 CH32V307RCT6 USB ISP 设备。','muted'))
        self.boot=QComboBox()
        self.boot.setPlaceholderText('请选择 BOOT 设备')
        self.boot.currentIndexChanged.connect(self.reset_image)
        self.scan=btn('刷新设备',self.scan_boot)
        self.release=btn('断开运行连接',self.release_link)
        self.release.hide()
        line=row()
        line.addWidget(self.boot,1)
        line.addWidget(self.release)
        line.addWidget(self.scan)
        l.addLayout(line)
        self.bootnote=label('等待扫描','muted')
        self.bootnote.setWordWrap(True)
        l.addWidget(self.bootnote)
        root.addSpacing(10)
        w,l=panel(22)
        root.addWidget(w)
        l.addWidget(label('2    选择固件','section'))
        self.image=QLineEdit()
        self.image.setReadOnly(True)
        self.image.setPlaceholderText('选择与板号匹配的 BIN 或 HEX 文件')
        self.pick=btn('浏览…',self.choose)
        line=row()
        line.addWidget(self.image,1)
        line.addWidget(self.pick)
        l.addLayout(line)
        self.fwinfo=label('','muted')
        self.fwinfo.setTextFormat(Qt.PlainText)
        self.fwinfo.setWordWrap(True)
        l.addWidget(self.fwinfo)
        self.verify=btn('仅校验',lambda:self.flash('verify'))
        self.write_flash=btn('烧录并复位',lambda:self.flash('flash'),'primary')
        l.addLayout(row(label('烧录会覆盖现有固件。操作期间请勿插拔 USB 设备。','muted'),None,self.verify,self.write_flash))
        self.reset_image()
        root.addStretch()
        return page

    def reset_image(self):
        self.image.clear()
        self.image_sha=None
        self.pick.setEnabled(bool(self.boot.currentData()))
        self.verify.setEnabled(False)
        self.write_flash.setEnabled(False)
        self.fwinfo.setText('请选择固件' if self.boot.currentData() else '请先选择 BOOT 设备')

    def release_link(self):
        self.disconnect()
        self.scan_boot()

    def scan_boot(self):
        if self.job:return
        self.boot.clear()
        self.reset_image()
        self.release.setVisible(bool(self.link))
        if self.link:
            self.bootnote.setText('运行连接仍打开，请先断开，再进入 BOOT 模式。')
            return
        self.bootnote.setText('正在扫描 USB ISP…')
        self.start_job('scan',isp.boot_targets)

    def start_job(self,op,fn):
        self.toggle.setEnabled(False)
        self.pages.widget(2).setEnabled(False)
        def worker():
            try:self.results.put((op,fn(),None))
            except Exception as e:self.results.put((op,None,str(e)))
        self.job=threading.Thread(target=worker)
        self.job.start()

    def finish_job(self):
        op,result,error=self.results.get()
        self.job=None
        self.pages.widget(2).setEnabled(True)
        self.toggle.setEnabled(True)
        if op=='scan':
            for uid,index in (result or {}).items():
                self.boot.addItem(f'USB ISP  #{index}    /    CH32V307RCT6    /    UID  {uid}',uid)
            self.boot.setCurrentIndex(-1)
            self.bootnote.setText(error or (f'找到 {len(result)} 个 BOOT 设备，请按 UID 选择' if result else '未找到 BOOT 设备。运行模式的 XHub-Core 不会显示在此处。'))
        else:
            if error or op=='flash':
                self.boot.clear()
                self.reset_image()
                self.bootnote.setText('继续操作前请重新刷新 BOOT 设备')
            self.fwinfo.setText(error or result)

    def choose(self):
        if not self.boot.currentData():return
        path,_=QFileDialog.getOpenFileName(self,'选择固件',str(Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[1]),'固件 (*.bin *.hex)')
        if path:
            self.reset_image()
            try:
                sha=isp.digest(Path(path))
                version.check_named_image(Path(path),sha)
                self.image.setText(path)
                self.image_sha=sha
                self.fwinfo.setText('SHA256   '+sha)
                self.verify.setEnabled(True)
                self.write_flash.setEnabled(True)
            except Exception as e:self.fwinfo.setText(str(e))

    def flash(self,op):
        uid=self.boot.currentData()
        if self.job or self.link or not uid or not self.image_sha:return
        path=Path(self.image.text())
        sha=self.image_sha
        if op=='flash' and QMessageBox.question(self,'确认覆盖固件',f'{path.name}\nBOOT UID  {uid}\nBOOT 无法识别板号，已核对 v1.0 / v1.2 并确认擦写复位？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        self.fwinfo.setText('正在复核 BOOT 设备与固件，请保持供电…')
        self.start_job(op,lambda:isp.execute(path,sha,uid,op))

    def connect_device(self):
        if self.link:self.disconnect();return
        self.link=Link(poll_ms=3)
        self.thread=threading.Thread(target=self.link.worker,daemon=True)
        self.thread.start()
        self.toggle.setText('取消')
        self.status.setText('●   连接中')
        self.feedback.setText('正在识别 XHub-Core')
        self.connected=False

    def disconnect(self,reason='已断开连接'):
        self.can.actual_rate=0
        self.can.finish_log()
        for b in self.buses:
            b.enable(False)
            b.actual.setText('未读取')
        if self.link:
            self.link.stop.set()
            self.thread.join(.7)
        self.link=None
        self.connected=False
        self.supported=False
        self.waiting=0
        self.errors=''
        self.drops.clear()
        self.queue_info.hide()
        self.rx_info.hide()
        self.toggle.setText('连接设备')
        self.details.setText('XHub-Core   /   USB FS')
        self.status.setText('●   未连接')
        self.status.setStyleSheet('')
        self.feedback.setText(reason)
        self.feedback.setToolTip(reason)

    def enqueue(self,p):
        if not self.link or not self.link.online or self.link.stop.is_set():raise RuntimeError('设备未连接')
        self.link.send.put_nowait((clock()+.5,p))

    def configure(self,b=None):
        if not self.supported or self.waiting:return
        if any(x.pending or x.timer.isActive() for x in self.buses):
            self.feedback.setText('请先停止发送并等待回执')
            return
        try:
            self.enqueue(config_packet(b.name,b.rates[b.rate.currentIndex()],b.fmt.currentText()) if b else config_packet())
            self.waiting=clock()+1
            for x in self.buses:x.enable(False)
            self.feedback.setText('正在读取设备配置' if not b else '正在应用配置')
        except (ValueError,RuntimeError,queue.Full) as e:self.feedback.setText(str(e) or '队列已满')

    def applied(self,c):
        self.waiting=0
        if self.can.actual_rate!=c.can_rate:
            self.can.load_bits=0
            self.can.load_window.clear()
        self.can.actual_rate=c.can_rate
        for b,r in zip(self.buses,[c.can_rate,c.serial_rate]):
            if r in b.rates:b.rate.setCurrentIndex(b.rates.index(r))
            if not b.can:b.fmt.setCurrentText(c.serial_format)
            b.actual.setText(f'当前  {r//1000} kbit/s' if b.can else f'当前  {r}  {c.serial_format}')
            b.enable(bool(r))
            b.apply.setEnabled(True)
            b.rate.setEnabled(True)
        self.feedback.setText({0:'设备配置已回读，重新上电后恢复默认值',1:'设备不支持此配置',2:'总线忙，请在空闲时重试',3:'配置失败，请检查接线与时钟'}.get(c.status,'配置错误'))

    def ingest(self,t,c,p):
        if c==0x91:
            m=parse_event(t,c,p)
            self.can.record_can(t,'RX',m.arbitration_id,m.data,m.dlc,('扩展' if m.extended else '标准')+('远程' if m.remote else ''))
        elif c==0x90:self.rs.receive(t,p)
        elif c in (0x85,0x86):
            ack=parse_event(t,c,p)
            (self.rs if c==0x85 else self.can).ack(t,ack.queued)
        elif c==0x8e:
            response=parse_event(t,c,p)
            if self.can.hw_reply:self.can.hw_reply(response)
        elif c==0x8a:self.applied(config_reply(t,p))
        elif c==0x82 and len(p)>=2:
            self.details.setText(version.label(self.link.usb_revision,p[0]))
        elif c==0x8c:
            rx=parse_event(t,c,p)
            self.rx_info.setText(f'接收队列  {rx.depth}/{rx.capacity}    ·    峰值 {rx.peak}    ·    累计入队 {rx.buffered}    ·    硬件溢出事件 {rx.hw_overruns}')
            self.rx_info.show()
        elif c==0x8b:
            q=parse_event(t,c,p)
            self.queue_info.setText(f'发送队列  {q.pending}/{q.capacity}    ·    峰值 {q.peak}    ·    硬件邮箱 {q.mailboxes}/3    |    发送完成 {q.completed}    ·    拒绝 {q.rejected}    ·    失败 {q.failed}    ·    接收丢弃 {q.rx_dropped}')
            self.queue_info.show()
        elif c==0x87 and len(p)>=15:
            self.errors=f'TEC {p[13]}   REC {p[14]}' if self.pages.currentIndex()==0 else ('发送有丢弃' if p[12] else '')

    def drain_events(self):
        l=self.link
        if not l:return
        deadline=clock()+.004
        for i in range(2000):
            if i and i%64==0 and clock()>=deadline:break
            try:self.ingest(*l.events.get_nowait())
            except queue.Empty:break
            except ValueError as e:self.feedback.setText(str(e))

    def poll(self):
        if self.job and not self.results.empty():
            self.finish_job()
        now=clock()
        l=self.link
        if l:
            if l.stop.is_set() or not self.thread.is_alive():
                self.disconnect(l.error or '设备已断开')
                return
            if l.online and not self.connected:
                self.details.setText('正在识别固件 · USB '+(l.usb_revision or '未知'))
                self.connected=True
                self.status.setText('●   已连接')
                self.status.setStyleSheet('color:#30b69a')
                self.toggle.setText('断开连接')
                self.supported=l.usb_revision in ('0107','0108','0109','010a','010b','010c','010d','0120')
                for index,baud in enumerate(self.rs.rates):
                    if baud>2000000:
                        self.rs.rate.model().item(index).setEnabled(l.usb_revision in ('010b','010c','010d','0120'))
                for b in self.buses:
                    b.rate.setCurrentIndex(b.rates.index(500000 if b.can else 115200))
                    b.fmt.setCurrentIndex(0)
                    b.clear()
                    b.note.clear()
                    b.enable(True)
                    b.actual.setText('固定  500 kbit/s' if b.can else '固定  115200  8N1')
                l.send.put_nowait(frame(2))
                if self.supported:self.configure()
                else:
                    self.can.actual_rate=500000
                    self.feedback.setText('当前固件固定速率，切换波特率需要 S3-dev1')
            if l.online and now>=self.next_stats:
                self.next_stats=now+1
                if not l.send.full():
                    query=frame(7)
                    if l.usb_revision in ('0109','010a','010b','010c','010d','0120'):query+=frame(11)
                    if l.usb_revision in ('010a','010b','010c','010d','0120'):query+=frame(12)
                    l.send.put_nowait(query)
            self.drain_events()
            if self.waiting and now>self.waiting:
                self.disconnect('配置回读超时，请重新连接')
                return
            self.drops.setText(f'{self.errors}    USB 错帧 {l.invalid}    主机丢弃 {l.drops}')
        if now-self.last>.095:
            self.last=now
            for b in self.buses:
                b.refresh(now)
                b.empty.setGeometry(b.table.viewport().rect())

    def closeEvent(self,e):
        if self.job:e.ignore();return
        self.disconnect()
        super().closeEvent(e)

if __name__=='__main__':
    app=QApplication(sys.argv)
    app.setStyle('Fusion')
    window=Window()
    if '--self-test' in sys.argv:
        import libusb_package
        assert libusb_package.get_libusb1_backend() is not None
        window.ingest(clock(),0x91,bytes.fromhex('00 21 03 00 00 01 04'))
        window.ingest(clock(),0x90,b'1234')
        window.poll()
        assert window.can.total==1 and window.rs.bytes==4
        window.close()
    else:
        window.show()
        sys.exit(app.exec())
