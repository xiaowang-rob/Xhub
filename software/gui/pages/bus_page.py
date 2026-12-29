"""CAN and RS485 bus page widget and table model."""
import codecs
import csv
import queue
import secrets
import struct
import time
from collections import OrderedDict, deque

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHeaderView,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from gui.services.device_service import HW_PERIODIC_REVISIONS, clock
from gui.theme import btn, combo, label, panel, row
from gui.widgets.bus_plot import BusRatePlot
from xhub_can import Capture, frame_bits, match_filter
from xhub_config import CAN_RATES, FORMATS, SERIAL_RATES
from xhub_modbus import Decoder, encode
from xhub_probe import can_tx, rs485_tx
from xhub_sdk import periodic_packet
from xhub_caps import require_can

FRAME_TYPES = ("标准数据", "扩展数据", "标准远程", "扩展远程")


def frame_fields(revision, flags, text):
    ext, rtr = bool(flags & 1), bool(flags & 2)
    require_can(revision, ext, rtr)
    data = b"" if rtr else bytes.fromhex(text)
    return dict(data=data, extended=ext, remote=rtr, dlc=int(text or "0") if rtr else len(data))


def frame_selector(index=0):
    box = combo(FRAME_TYPES)
    box.setCurrentIndex(index)
    return box


def tx_description(packet):
    if packet[2] == 6:
        return "标准", packet[7]
    flags = packet[5]
    return ("扩展" if flags & 1 else "标准") + ("远程" if flags & 2 else ""), packet[10]


_FOREGROUND = Qt.ForegroundRole
_TABLE_ROLES = (Qt.DisplayRole, Qt.ToolTipRole, _FOREGROUND)


class Rows(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.head = []
        self.rows = []

    def replace(self, head, rows, keys=None):
        if keys is not None and keys == getattr(self, "keys", None) and head == self.head:
            old, self.rows = self.rows, rows
            if rows != old:
                first = next(i for i, r in enumerate(rows) if r != old[i])
                last = next(i for i in range(len(rows) - 1, -1, -1) if rows[i] != old[i])
                self.dataChanged.emit(self.index(first, 0), self.index(last, len(head) - 1))
            return
        self.keys = keys
        self.beginResetModel()
        self.head, self.rows = head, rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.head)

    def data(self, i, role=Qt.DisplayRole):
        if role not in _TABLE_ROLES or not i.isValid():
            return
        col = i.column()
        if role == _FOREGROUND:
            if col == 1:
                return QColor("#32b89c" if self.rows[i.row()][1] == "RX" else "#539bf5")
            return
        return self.rows[i.row()][col]

    def headerData(self, i, orient, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orient == Qt.Horizontal:
            return self.head[i]


class Bus(QWidget):
    def __init__(self, app, can: bool):
        super().__init__()
        self.app = app
        self.jobs = []
        self.plan = [("", "", 1000, 0)] * 8
        self.capture = None
        self.actual_rate = 0
        self.can = can
        self.utf8 = codecs.getincrementaldecoder("utf-8")("replace")
        self.name = "can" if can else "rs485"
        self.rates = CAN_RATES if can else SERIAL_RATES
        self.pending = deque()
        self.decoder = Decoder()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.send)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        self.rate = combo([f"{n // 1000} kbit/s" if can else str(n) for n in self.rates])
        self.rate.setCurrentIndex(self.rates.index(500000 if can else 115200))
        self.fmt = combo(FORMATS)
        self.apply = btn("应用配置", lambda: app.configure(self))
        self.actual = label("未读取", "muted")
        top = row(label("CAN" if can else "RS485", "title"), self.actual, None, label("波特率", "muted"), self.rate)
        if not can:
            top.addWidget(self.fmt)
        top.addWidget(self.apply)
        if can:
            self.load = label("负载估算  —", "muted")
            self.load.setToolTip("近 1 秒收帧与发送入队，含位填充与帧间隔，不包含错误帧和重发")
            top.insertWidget(2, self.load)
        root.addLayout(top)

        w, l = panel()
        root.addWidget(w, 1)
        self.mode = combo(["按 ID 汇总", "逐帧记录"] if can else ["HEX", "UTF-8", "Modbus RTU", "Modbus ASCII"])
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("筛选 ID / 数据" if can else "筛选报文 / 字段")
        if can:
            self.filter.setPlaceholderText("ID:123,200-2FF  RX")
            self.filter.setToolTip("空格组合方向 RX / TX、精确 ID 或范围、数据。示例 RX ID:123,200-2FF AA BB")
        self.filter.setClearButtonEnabled(True)
        self.filter.setMaximumWidth(205)
        self.pause = btn("暂停显示", self.freeze)
        self.pause.setCheckable(True)
        self.plot_toggle = btn("速率曲线", self.toggle_plot)
        self.plot_toggle.setCheckable(True)
        self.plot_toggle.setToolTip("展开/收起 pyqtgraph 实时速率与负载波形")
        self.empty = label("等待 CAN 报文" if can else "等待 RS485 数据", "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        monitor = row(
            label("报文监视", "section"),
            self.mode,
            self.filter,
            None,
            self.plot_toggle,
            self.pause,
            btn("清空", self.clear),
            btn("导出 CSV", self.export),
        )
        if can:
            self.log_button = btn("持续记录", self.toggle_log)
            self.log_button.setToolTip("保存所有 CAN 收发记录，不受筛选和暂停显示影响")
            monitor.addWidget(self.log_button)
        l.addLayout(monitor)

        self.plot_widget = BusRatePlot(can=can)
        self.plot_widget.hide()
        l.addWidget(self.plot_widget)

        self.table = QTableView()
        self.model = Rows()
        self.table.setModel(self.model)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.setFont(QFont("Consolas", 10))
        self.table.doubleClicked.connect(self.copy_row)
        self.empty.setParent(self.table.viewport())
        l.addWidget(self.table, 1)

        self.metrics = label("", "muted")
        self.metrics.setMinimumHeight(20)
        l.addLayout(row(self.metrics, None, label("双击报文查看详情", "muted")))

        w, l = panel()
        root.addWidget(w)
        self.repeat = btn("启动周期", self.cycle)
        self.interval = QSpinBox()
        self.interval.setRange(10, 60000)
        self.interval.setValue(1000)
        self.interval.setSuffix(" ms")
        self.note = label("", "muted")
        self.note.setMaximumWidth(390)
        controls = row(label("发送", "section"), self.note, None, label("周期", "muted"), self.interval, self.repeat)
        if can:
            self.multi = btn("多 ID 周期", self.edit_tasks)
            controls.addWidget(self.multi)
            self.hardware = btn("硬件周期", self.hardware_dialog)
            self.hardware.setEnabled(False)
            self.hardware.setToolTip("单 ID · 板载定时器")
            self.hw_reply = None
            controls.addWidget(self.hardware)
        l.addLayout(controls)

        self.quick = QWidget()
        self.station = QSpinBox()
        self.station.setRange(1, 247)
        self.fn = combo(["03  读保持寄存器", "04  读输入寄存器"])
        self.addr = QSpinBox()
        self.addr.setRange(0, 65535)
        self.qty = QSpinBox()
        self.qty.setRange(1, 125)
        quick = row(
            label("站号", "muted"),
            self.station,
            self.fn,
            label("起始地址", "muted"),
            self.addr,
            label("数量", "muted"),
            self.qty,
            None,
            btn("填入报文", self.fill),
        )
        quick.setContentsMargins(0, 0, 0, 0)
        self.quick.setLayout(quick)
        l.addWidget(self.quick)

        self.payload = QLineEdit()
        self.payload.setFont(QFont("Consolas", 10))
        self.ident = QLineEdit("123")
        self.ident.setFixedWidth(112)
        self.dlc = label("DLC 0", "muted")
        self.auto = QCheckBox("自动校验")
        self.auto.setChecked(True)
        line = row()
        self.frame_type = frame_selector()
        if can:
            self.frame_type.currentIndexChanged.connect(self.change_frame)
            self.payload.setPlaceholderText("0～8 字节 HEX")
            for item in [self.frame_type, label("ID  0x"), self.ident, self.dlc]:
                line.addWidget(item)
        else:
            line.addWidget(self.auto)
        line.addWidget(self.payload, 1)
        self.once = btn("发送一次", self.send, "primary")
        line.addWidget(self.once)
        l.addLayout(line)

        self.mode.currentIndexChanged.connect(self.switch)
        self.payload.textChanged.connect(self.preview)
        self.filter.textChanged.connect(self.dirty_view)
        self.mode.setToolTip(
            "切换串口解析模式会清空当前串口记录"
            if not can
            else "按方向、ID 和帧类型统计。汇总使用近 0.5 秒的主机时间均值，低频使用最近间隔。逐帧显示相邻间隔。"
        )
        self.clear()
        self.switch()
        self.enable(False)

    def change_frame(self, index):
        if bool(index & 2) != getattr(self, "_remote", False):
            self._remote = bool(index & 2)
            self.payload.clear()
        self.payload.setPlaceholderText("请求 DLC，输入 0～8" if index & 2 else "0～8 字节 HEX")
        self.preview()

    def toggle_plot(self):
        self.plot_widget.setVisible(self.plot_toggle.isChecked())

    def hardware_dialog(self):
        if self.timer.isActive() or self.pending or self.app.waiting:
            self.note.setText("请先停止软件周期并等待回执")
            return
        link = self.app.link
        if not link or link.usb_revision not in HW_PERIODIC_REVISIONS or not self.actual_rate:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("CAN · 硬件周期")
        dialog.setMinimumWidth(490)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label("板载定时器  ·  单帧", "section"))
        grid = QGridLayout()
        ident = QLineEdit(self.ident.text())
        data = QLineEdit(self.payload.text())
        kind = frame_selector(self.frame_type.currentIndex())
        interval = QSpinBox()
        interval.setRange(max(200, (150000000 + self.actual_rate - 1) // self.actual_rate), 60000)
        interval.setValue(1000)
        interval.setSuffix(" µs")
        frequency = label("", "muted")

        def refresh():
            frequency.setText(f"{1000000 / interval.value():.2f} Hz")

        def select_format():
            bits = 175 if kind.currentIndex() & 1 else 150
            interval.setMinimum(max(200, (bits * 1000000 + self.actual_rate - 1) // self.actual_rate))
            data.setPlaceholderText("请求 DLC 0～8" if kind.currentIndex() & 2 else "0～8 字节 HEX")

        def changed(index):
            if bool(index & 2) != bool(changed.previous & 2):
                data.clear()
            changed.previous = index
            select_format()

        changed.previous = kind.currentIndex()
        kind.currentIndexChanged.connect(changed)
        select_format()
        interval.valueChanged.connect(refresh)
        refresh()
        for i, (name, field) in enumerate([("帧类型", kind), ("ID (HEX)", ident), ("数据 / RTR DLC", data), ("周期", interval)]):
            grid.addWidget(label(name, "muted"), i, 0)
            grid.addWidget(field, i, 1)
        grid.addWidget(frequency, 3, 2)
        layout.addLayout(grid)
        state = label("尚未启动", "muted")
        counts = label("完成 0    跳过 0", "muted")
        layout.addWidget(state)
        layout.addWidget(counts)
        layout.addWidget(label("每 100 ms 续期，500 ms 未续期自动停止。关闭窗口请求停止。", "muted"))
        timer = QTimer(dialog)
        timer.setInterval(100)
        token = 0
        pending = 0
        deadline = 0.0

        def reset(message):
            nonlocal token, pending
            token = pending = 0
            timer.stop()
            start.setEnabled(True)
            update.setEnabled(False)
            stop.setEnabled(False)
            state.setText(message)

        def issue(op):
            nonlocal pending, token, deadline
            if op != 4 and pending:
                return
            if op != 1 and not token:
                return
            try:
                if self.app.link is not link or not link.online or link.stop.is_set():
                    raise RuntimeError("连接已断开")
                tag = (secrets.randbits(32) or 1) if op == 1 else token
                args = {}
                if op in (1, 2):
                    args = dict(
                        arbitration_id=int(ident.text(), 16),
                        **frame_fields(link.usb_revision, kind.currentIndex(), data.text()),
                        period_us=interval.value(),
                    )
                packet = periodic_packet(op, tag, **args)
                self.app.enqueue(packet, ttl_s=0.1)
            except ValueError as exc:
                state.setText(str(exc) or "请检查 ID、数据或 DLC")
                return
            except (RuntimeError, queue.Full):
                reset("无法发送，已中断续期，等待板端超时停发")
                return
            token = tag
            pending = op
            deadline = clock() + 0.30
            start.setEnabled(False)
            stop.setEnabled(op != 4)
            if op in (1, 4):
                update.setEnabled(False)
            if op != 3:
                state.setText("等待板端回执…")
            if not timer.isActive():
                timer.start()

        def response(r):
            nonlocal pending
            if not pending or r.op != pending:
                return
            if r.status:
                reset(
                    {
                        1: "参数无效，请检查周期与波特率",
                        2: "总线忙，请稍后重试",
                        3: "任务已结束或会话不匹配",
                    }[r.status]
                )
                return
            if r.token != token:
                return
            pending = 0
            counts.setText(f"提交 {r.submitted}    完成 {r.completed}    跳过 {r.skipped}    在途 {int(r.pending)}")
            if not r.active:
                reset("已停发，最后一帧可能仍在总线上" if r.pending else "已停止")
                return
            update.setEnabled(True)
            state.setText(f"运行中    {r.period_us} µs    {1000000 / r.period_us:.2f} Hz")

        def tick():
            if self.app.link is not link or not link.online:
                reset("设备已断开，已中断续期")
                dialog.reject()
            elif pending:
                if clock() > deadline:
                    reset("回执超时，已中断续期，等待板端停发")
            elif token:
                issue(3)

        start = btn("启动", lambda: issue(1))
        update = btn("应用更新", lambda: issue(2))
        stop = btn("停止", lambda: issue(4))
        for button in (start, update, stop):
            button.setAutoDefault(False)
        layout.addLayout(row(start, update, None, stop))
        reset("尚未启动")
        timer.timeout.connect(tick)
        self.hw_reply = response
        try:
            dialog.exec()
        finally:
            if token and pending != 4:
                issue(4)
            timer.stop()
            self.hw_reply = None
            dialog.deleteLater()

    def edit_tasks(self):
        if self.jobs:
            self.stop()
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("多 ID 周期发送")
        dialog.resize(790, 465)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label("每行一个任务  ·  远程帧在数据栏填请求 DLC（0～8）", "section"))
        grid = QGridLayout()
        for j, title in enumerate(("ID (HEX)", "数据 (HEX) / RTR DLC", "周期 (ms)", "帧类型")):
            grid.addWidget(label(title, "muted"), 0, j)
        fields = []
        for n in range(8):
            ident, data, period, flags = self.plan[n]
            a, b = QLineEdit(ident), QLineEdit(data)
            a.setMaximumWidth(112)
            b.setFont(QFont("Consolas", 10))
            c = QSpinBox()
            c.setRange(10, 60000)
            c.setValue(period)
            kind = frame_selector(flags)
            kind.setProperty("rtr", bool(flags & 2))

            def switch_row(index, box=kind, field=b):
                if bool(index & 2) != box.property("rtr"):
                    field.clear()
                    box.setProperty("rtr", bool(index & 2))
                field.setPlaceholderText("DLC 0～8" if index & 2 else "0～8 字节 HEX")

            kind.currentIndexChanged.connect(switch_row)
            switch_row(flags)
            fields.append((a, b, c, kind))
            for j, item in enumerate(fields[-1]):
                grid.addWidget(item, n + 1, j)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)
        hint = label("停止后可再次编辑，切换页面或断开设备会停止发送。", "muted")
        layout.addWidget(hint)

        def accept():
            plan = [(a.text().strip(), b.text().strip(), c.value(), k.currentIndex()) for a, b, c, k in fields]
            jobs = []
            for n, (ident, text, period, flags) in enumerate(plan, 1):
                if not ident and not text:
                    continue
                try:
                    i = int(ident, 16)
                    args = frame_fields(self.app.service.usb_revision, flags, text)
                    packet = can_tx(i, **args)
                    data = args["data"]
                except ValueError as exc:
                    hint.setText(f"第 {n} 行有误  {exc}")
                    return
                jobs.append((packet, i, data, period / 1000))
            if not jobs:
                hint.setText("请至少填写一个 ID")
                return
            if not self.once.isEnabled() or self.pending or not self.app.connected:
                hint.setText("请检查连接并等待上一条回执")
                return
            self.plan = plan
            dialog.accept()
            self.start_jobs(jobs)

        launch = btn("启动发送", accept, "primary")
        cancel = btn("取消", dialog.reject)
        for item in (launch, cancel):
            item.setAutoDefault(False)
        layout.addLayout(row(None, cancel, launch))
        dialog.exec()
        dialog.deleteLater()

    def start_jobs(self, jobs):
        now = clock()
        self.jobs = [[now, *job] for job in jobs]
        for item in (self.frame_type, self.ident, self.payload, self.once, self.interval, self.repeat, self.mode):
            item.setEnabled(False)
        self.multi.setText(f"停止多 ID  ·  {len(jobs)}")
        self.timer.start(2)
        self.send()

    def send_due(self):
        now = clock()
        due = []
        for job in self.jobs:
            when, packet, i, data, period = job
            if now < when:
                continue
            missed = int((now - when) / period)
            self.skipped += missed
            job[0] = when + (missed + 1) * period
            due.append((packet, i, data))
        if not due:
            return
        self.app.enqueue(b"".join(packet for packet, _, _ in due))
        self.pending.extend((now, i, data, tx_description(p)) for p, i, data in due)

    def toggle_log(self):
        if self.capture:
            self.finish_log()
            return
        name = time.strftime("Xhub-CAN-%Y%m%d-%H%M%S.csv")
        path, _ = QFileDialog.getSaveFileName(
            self, "持续记录到新文件", name, "CSV (*.csv)", options=QFileDialog.DontConfirmOverwrite
        )
        if not path or not self.app.connected:
            return
        try:
            self.capture = Capture(path)
        except FileExistsError:
            QMessageBox.warning(self, "无法开始记录", "文件已存在，请使用新文件名。")
            return
        except OSError as e:
            QMessageBox.warning(self, "无法开始记录", str(e))
            return
        self.log_button.setText("停止记录")
        self.log_button.setToolTip(path)

    def finish_log(self):
        log, self.capture = self.capture, None
        if log is None:
            return
        log.close()
        self.log_button.setText("持续记录")
        self.log_button.setToolTip("保存所有 CAN 收发记录，不受筛选和暂停显示影响")
        if log.error:
            QMessageBox.warning(self, "记录中断", log.error)
        else:
            self.note.setText(f"已保存 {log.count} 条记录")

    def fill(self):
        if self.addr.value() + self.qty.value() > 65536:
            self.note.setText("寄存器范围越界")
            return
        self.auto.setChecked(True)
        self.payload.setText(
            struct.pack(">BBHH", self.station.value(), 3 + self.fn.currentIndex(), self.addr.value(), self.qty.value())
            .hex(" ")
            .upper()
        )
        self.note.setText("已填入读请求，发送时生成校验")

    def dirty_view(self):
        self.dirty = True

    def switch(self):
        self.stop()
        self.quick.setVisible(not self.can and self.mode.currentIndex() >= 2)
        if not self.can:
            self.decoder = Decoder(self.mode.currentIndex() == 3)
            self.auto.setVisible(self.mode.currentIndex() >= 2)
            self.payload.clear()
            self.clear()
        self.payload.setPlaceholderText(
            ("请求 DLC，输入 0～8" if self.frame_type.currentIndex() & 2 else "HEX 数据，最多 8 字节")
            if self.can
            else [
                "HEX 字节，最多 256 字节",
                "输入 UTF-8 文本",
                "例  01 03 00 00 00 02  ·  HEX",
                "例  01 03 00 00 00 02  ·  HEX 转 ASCII",
            ][self.mode.currentIndex()]
        )
        self.dirty = True
        self.pause.setChecked(False)
        self.freeze()
        self.refresh(clock())

    def clear(self):
        self.history = deque(maxlen=5000)
        self.latest = OrderedDict()
        self.next_expiry = float("inf")
        self.arrivals = deque()
        self.load_window = deque()
        self.load_bits = 0
        self.total = self.tx = self.rejected = self.bytes = self.skipped = 0
        self.start = clock()
        self.last_rx = None
        self.decoder.buf.clear()
        self.utf8.reset()
        self.plot_widget.clear()
        self.dirty = True
        self.pause.setChecked(False)
        self.freeze()

    def freeze(self):
        self.pause.setText("继续显示" if self.pause.isChecked() else "暂停显示")
        self.dirty = True

    def enable(self, online):
        online = online and not self.app.service.read_only
        if not online:
            self.stop()
            self.pending.clear()
        self.once.setEnabled(online)
        self.repeat.setEnabled(online)
        if self.can:
            self.hardware.setEnabled(bool(online and self.app.link and self.app.link.usb_revision in HW_PERIODIC_REVISIONS))
            self.multi.setEnabled(online)
            self.log_button.setEnabled(online or self.app.service.read_only or bool(self.capture))
        self.apply.setEnabled(online and self.app.supported)
        self.rate.setEnabled(self.apply.isEnabled())
        self.fmt.setEnabled(self.apply.isEnabled())

    def preview(self):
        try:
            text = self.payload.text()
            n = int(text or "0") if self.frame_type.currentIndex() & 2 else len(bytes.fromhex(text))
        except ValueError:
            n = -1
        self.dlc.setText(f"DLC {n}" if 0 <= n <= 8 else "DLC —")

    def build(self):
        text = self.payload.text()
        if self.can:
            ident = int(self.ident.text(), 16)
            args = frame_fields(self.app.service.usb_revision, self.frame_type.currentIndex(), text)
            return can_tx(ident, **args), ident, args["data"]
        mode = self.mode.currentIndex()
        data = text.encode() if mode == 1 else bytes.fromhex(text)
        if mode >= 2 and self.auto.isChecked():
            data = encode(data, mode == 3)
        return rs485_tx(data), None, data

    def cycle(self):
        if self.timer.isActive():
            self.stop()
            return
        try:
            self.scheduled = self.build()
        except ValueError as e:
            self.note.setText(str(e))
            return
        if self.can:
            self.multi.setEnabled(False)
        self.timer.start(self.interval.value())
        self.repeat.setText("停止周期")
        for w in [self.frame_type, self.payload, self.interval, self.ident, self.auto, self.quick, self.mode, self.once]:
            w.setEnabled(False)
        self.send()

    def stop(self):
        self.timer.stop()
        if self.jobs:
            self.jobs = []
            self.repeat.setEnabled(True)
        if self.can:
            self.multi.setEnabled(self.repeat.isEnabled())
        self.repeat.setText("启动周期")
        for w in [self.frame_type, self.payload, self.interval, self.ident, self.auto, self.quick, self.mode]:
            w.setEnabled(True)
        self.once.setEnabled(self.repeat.isEnabled())

    def send(self):
        try:
            if self.jobs and all(job[0] > clock() for job in self.jobs):
                return
            if self.pending and self.timer.isActive():
                self.app.drain_events()
                if not self.timer.isActive():
                    return
                if self.pending:
                    if clock() - self.pending[0][0] > 1:
                        self.stop()
                        self.note.setText("回执超时，请重新连接")
                    else:
                        if self.jobs:
                            now = clock()
                            for job in self.jobs:
                                if now >= job[0]:
                                    skipped = int((now - job[0]) / job[4]) + 1
                                    self.skipped += skipped
                                    job[0] += skipped * job[4]
                        else:
                            self.skipped += 1
                    return
            if self.pending:
                raise ValueError("等待设备回执")
            if self.jobs:
                return self.send_due()
            packet, i, data = self.scheduled if self.timer.isActive() else self.build()
            self.app.enqueue(packet)
            self.pending.append((clock(), i, data, tx_description(packet) if self.can else self.mode.currentIndex()))
            self.note.setText("等待设备回执")
        except (ValueError, RuntimeError, queue.Full) as e:
            self.note.setText(str(e) or "发送队列已满")
            self.stop()

    def ack(self, t, ok):
        if not self.pending:
            return
        _, i, data, mode = self.pending.popleft()
        if not ok:
            self.rejected += 1
            self.note.setText("设备拒绝入队，检查接口和总线")
            self.stop()
            return
        self.tx += 1
        self.note.setText("已入队  ·  未确认对端接收")
        if self.can:
            kind, dlc = mode
            self.record_can(t, "TX", i, data, dlc, kind)
        else:
            info = data.decode(errors="replace") if mode == 1 else ""
            if mode >= 2:
                info = "  ".join(s for _, s in Decoder(mode == 3).feed(data, True))
            self.record_serial(t, "TX", data, info)

    def record_can(self, t, d, i, data, dlc, kind):
        key = (d, i, kind)
        if d == "RX":
            self.total += 1
            self.arrivals.append((t, 1))
        prev = self.latest.get(key)
        dt = t - prev[0] if prev else 0
        count = prev[1] + 1 if prev else 1
        f = f"{1 / dt:.1f}" if dt > 0 else "—"
        ms = f"{dt * 1000:.2f}" if dt > 0 else "—"
        r = (
            f"{max(t - self.start, 0):.4f}",
            d,
            f"{i:08X}" if kind.startswith("扩展") else f"{i:03X}",
            kind,
            str(dlc),
            data.hex(" ").upper(),
            ms,
            f,
            str(count),
        )
        samples = prev[3] if prev else deque(maxlen=1025)
        if prev and dt < 0:
            samples.clear()
        samples.append(t)
        while len(samples) > 2 and samples[0] < t - 0.5:
            samples.popleft()
        self.latest[key] = [t, count, r, samples, t + max(2, 3 * dt), None]
        if len(self.latest) > 5000:
            self.latest.popitem(last=False)
        self.history.append(r)
        bits = frame_bits(i, data, dlc, kind.startswith("扩展"), "远程" in kind)
        self.load_window.append((t, bits))
        self.load_bits += bits
        if self.capture:
            self.capture.push(t, r)
        self.dirty = True

    def summary_rows(self, now):
        self.next_expiry = float("inf")
        rows = []
        for entry in self.latest.values():
            ts, _, raw, samples, expires, cached = entry
            if now >= expires:
                if cached is None or cached[7] != "0.0":
                    entry[5] = (*raw[:7], "0.0", raw[8])
            else:
                if expires < self.next_expiry:
                    self.next_expiry = expires
                if cached is None and len(samples) <= 2:
                    entry[5] = raw
                elif cached is None:
                    span = ts - samples[0]
                    if span > 0:
                        period = span / (len(samples) - 1)
                        entry[5] = (*raw[:6], f"{period * 1000:.2f}", f"{1 / period:.1f}", raw[8])
                    else:
                        entry[5] = (*raw[:6], "—", "—", raw[8])
            rows.append(entry[5])
        return rows

    def record_serial(self, t, d, data, info):
        self.history.append((f"{max(t - self.start, 0):.4f}", d, str(len(data)), data.hex(" ").upper(), info))
        if d == "RX":
            self.total += 1
        self.dirty = True

    def receive(self, t, data):
        self.last_rx = t
        self.bytes += len(data)
        self.arrivals.append((t, len(data)))
        mode = self.mode.currentIndex()
        if mode < 2:
            self.record_serial(t, "RX", data, self.utf8.decode(data) if mode else "")
        else:
            for raw, info in self.decoder.feed(data):
                self.record_serial(t, "RX", raw, info)

    def refresh(self, t):
        if (
            not self.can
            and self.decoder.buf
            and self.last_rx
            and t - self.last_rx > max(0.1, 800 / self.rates[self.rate.currentIndex()])
        ):
            for raw, info in self.decoder.feed(b"", True):
                self.record_serial(self.last_rx, "RX", raw, info)
        while self.arrivals and self.arrivals[0][0] < t - 1:
            self.arrivals.popleft()
        load_pct = 0.0
        if self.can:
            while self.load_window and self.load_window[0][0] < t - 1:
                self.load_bits -= self.load_window.popleft()[1]
            if self.actual_rate:
                load_pct = self.load_bits * 100.0 / self.actual_rate
                self.load.setText(f"负载估算  {load_pct:.1f}%")
            else:
                self.load.setText("负载估算  —")
            if self.capture:
                if self.capture.error:
                    self.finish_log()
                else:
                    self.log_button.setText(f"停止记录  {self.capture.count}")
        speed = len(self.arrivals) if self.can else sum(n for _, n in self.arrivals)
        if not self.pause.isChecked():
            plot_val = float(speed) if self.can else (speed / 1024.0)
            self.plot_widget.push(t, plot_val, load_pct)
        rate = f"{speed} 帧/s" if self.can else f"{speed} B/s    ·    {self.bytes} B"
        self.metrics.setText(
            f"RX  {self.total}    ·    {rate}    |    TX 入队  {self.tx}    ·    拒绝  {self.rejected}    ·    跳过周期  {self.skipped}"
        )
        if self.can and not self.mode.currentIndex() and t >= self.next_expiry:
            self.dirty = True
        if not self.dirty or self.pause.isChecked():
            return
        self.dirty = False
        summary = self.can and not self.mode.currentIndex()
        rows = self.summary_rows(t) if summary else list(self.history)
        query = self.filter.text().strip().upper()
        invalid = ""
        if query and self.can:
            try:
                rows = list(filter(match_filter(query), rows))
            except ValueError as exc:
                invalid = str(exc)
                rows = []
        elif query:
            rows = [r for r in rows if query in " ".join(r[2:]).upper()]
        head = (
            ["时间 / s", "方向", "ID (HEX)", "类型", "DLC", "数据 (HEX)", "周期 ms", "Hz", "累计"]
            if self.can
            else ["时间 / s", "方向", "字节", "原始数据 (HEX)", "解析 / 文本"]
        )
        scroll = self.table.verticalScrollBar()
        follow = scroll.value() == scroll.maximum()
        pos = scroll.value()
        resize = not self.model.head
        keys = (list(self.latest) if not query else [r[1:4] for r in rows]) if summary else None
        self.model.replace(head, rows, keys)
        if resize:
            hdr = self.table.horizontalHeader()
            for j, width in enumerate(
                [88, 52, 105, 134, 46, 220, 88, 80, 76] if self.can else [100, 60, 62, 300, 340]
            ):
                hdr.resizeSection(j, width)
            hdr.setSectionResizeMode(5 if self.can else 4, QHeaderView.Stretch)
        if follow and not summary:
            self.table.scrollToBottom()
        else:
            scroll.setValue(pos)
        self.empty.setText(
            (invalid or "没有匹配的记录") if query else ("等待 CAN 报文" if self.can else "等待 RS485 数据")
        )
        self.empty.setVisible(not rows)
        self.empty.setGeometry(self.table.viewport().rect())

    def copy_row(self, i):
        r = self.model.rows[i.row()]
        box = QMessageBox(self)
        box.setWindowTitle("报文详情")
        box.setTextFormat(Qt.PlainText)
        box.setText("\n".join(f"{k}    {v}" for k, v in zip(self.model.head, r)))
        box.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.exec()

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出当前视图", self.name + ".csv", "CSV (*.csv)")
        if path:
            try:
                with open(path, "w", encoding="utf-8-sig", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow(self.model.head)
                    for r in self.model.rows:
                        writer.writerow(["'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s for s in r])
            except OSError as e:
                QMessageBox.warning(self, "保存失败", str(e))
