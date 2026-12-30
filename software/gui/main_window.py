"""Main window composing DeviceService, Fluent theme, Bus pages, and Firmware ISP page."""
import queue
import sys
import xhub_caps as caps
from pathlib import Path

from PySide6.QtCore import QSize, QTimer
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from gui.pages.bus_page import Bus
from gui.widgets.update_control import UpdateControl
from gui.pages.firmware_page import build_firmware_page
from gui.services.device_service import DeviceService, clock
from gui.theme import apply_theme, btn, icon, label, panel, row
from xhub_config import config_packet, config_reply
import xhub_isp as isp
from xhub_sdk import parse_event
from xhub_tap import unpack_status, controller_busy
import xhub_version as version


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Xhub-tool " + version.V["tool"])
        self.resize(1340, 840)
        self.setMinimumSize(1120, 680)

        self.service = DeviceService(poll_ms=3)
        self.waiting = 0
        self.dark = True

        base = QWidget()
        self.setCentralWidget(base)
        shell = QHBoxLayout(base)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(176)
        shell.addWidget(rail)
        nav = QVBoxLayout(rail)
        nav.setContentsMargins(12, 25, 12, 20)
        nav.setSpacing(7)
        nav.addWidget(label("  XHub", "brand"))
        nav.addSpacing(20)

        self.group = QButtonGroup(self)
        self.pages = QStackedWidget()
        self.can = Bus(self, True)
        self.rs = Bus(self, False)
        self.buses = [self.can, self.rs]
        paths = [
            "M3 5h5v5H3z M16 14h5v5h-5z M5 10v6h11 M8 7h11v7",
            "M2 12h4V5h5v14h5v-7h6",
            "M5 5h14v14H5z M9 2v3 M15 2v3 M9 19v3 M15 19v3 M2 9h3 M2 15h3 M19 9h3 M19 15h3 M9 9h6v6H9z",
        ]
        self.setWindowIcon(icon(paths[0]))
        for i, (name, page) in enumerate(zip(["CAN", "RS485", "固件"], [*self.buses, self.firmware()])):
            b = btn("   " + name, None, "nav")
            b.setIcon(icon(paths[i]))
            b.setIconSize(QSize(20, 20))
            b.setCheckable(True)
            self.group.addButton(b, i)
            nav.addWidget(b)
            self.pages.addWidget(page)
        self.group.button(0).setChecked(True)
        self.group.idClicked.connect(self.navigate)
        nav.addStretch()
        self.updates = UpdateControl(self)
        nav.addWidget(self.updates.button)
        self.theme = btn("浅色模式", self.change_theme, "nav")
        self.theme.setIcon(icon("M12 5a7 7 0 1 0 7 7 7 7 0 0 1-7-7Z"))
        nav.addWidget(self.theme)
        nav.addWidget(label("   Xhub-tool   " + version.V["tool"], "muted"))

        main = QVBoxLayout()
        main.setContentsMargins(22, 18, 22, 12)
        main.setSpacing(16)
        shell.addLayout(main, 1)

        w, l = panel(12)
        self.status = label("●   未连接", "muted")
        self.details = label("XHub-Core   /   USB FS", "muted")
        self.toggle = btn("连接设备", self.connect_device, "primary")
        l.addLayout(row(self.status, self.details, None, self.toggle))
        self.typec = label("", "muted")
        self.typec.hide()
        self.typec_seen = 0.0
        l.addWidget(self.typec)
        self.runtime_bar = w
        main.addWidget(w)
        main.addWidget(self.pages, 1)

        self.feedback = label("选择连接设备后开始监听", "muted")
        self.feedback.setMaximumWidth(675)
        self.drops = label("", "muted")
        main.addLayout(row(self.feedback, None, self.drops))

        self.style_ui()
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.poll)
        self.tick.start(20)
        self.last = 0
        self.next_stats = 0
        self.rx_info = label("", "muted")
        self.can.layout().insertWidget(1, self.rx_info)
        self.queue_info = label("", "muted")
        self.can.layout().insertWidget(1, self.queue_info)
        self.queue_info.hide()
        self.rx_info.hide()
        self.errors = ""

    # Compatibility properties delegating to DeviceService
    @property
    def link(self):
        return self.service.link

    @link.setter
    def link(self, value):
        self.service.link = value

    @property
    def thread(self):
        return self.service.thread

    @thread.setter
    def thread(self, value):
        self.service.thread = value

    @property
    def connected(self):
        return self.service.connected

    @connected.setter
    def connected(self, value):
        self.service.connected = bool(value)

    @property
    def supported(self):
        return self.service.supported

    @supported.setter
    def supported(self, value):
        self.service.supported = bool(value)

    @property
    def job(self):
        return self.service.job

    @job.setter
    def job(self, value):
        self.service.job = value

    @property
    def results(self):
        return self.service.results

    def navigate(self, i):
        for b in self.buses:
            b.stop()
        self.group.button(i).setChecked(True)
        self.errors = ""
        self.pages.setCurrentIndex(i)
        self.runtime_bar.setVisible(i != 2)
        self.drops.setVisible(i != 2)
        self.feedback.setVisible(i != 2)
        if i < 2:
            self.buses[i].dirty = True
        elif not self.service.job:
            self.fw_updates.enter()
            self.scan_boot()

    def change_theme(self):
        self.dark = not self.dark
        self.theme.setText("浅色模式" if self.dark else "深色模式")
        self.style_ui()

    def style_ui(self):
        apply_theme(self, self.dark)
        for b in self.buses:
            b.plot_widget.apply_theme(self.dark)

    def firmware(self):
        return build_firmware_page(self)

    def reset_image(self):
        self.image.clear()
        self.image_sha = None
        self.image_hw = None
        self.pick.setEnabled(bool(self.boot.currentData()))
        self.verify.setEnabled(False)
        self.write_flash.setEnabled(False)
        self.fwinfo.setText("请选择固件" if self.boot.currentData() else "请先选择 BOOT 设备")

    def release_link(self):
        self.disconnect()
        self.scan_boot()

    def scan_boot(self):
        self.fw_updates.refresh()
        self.release.setVisible(bool(self.service.link))
        if self.service.read_only or (not self.service.link and controller_busy()):
            self.boot.clear()
            self.reset_image()
            self.bootnote.setText("控制端正在运行，请先退出 SDK 再进行固件操作")
            return
        if self.service.job:
            return
        self.boot.clear()
        self.reset_image()
        if self.service.link:
            self.bootnote.setText("运行连接仍打开，请先断开，再进入 BOOT 模式。")
            return
        self.bootnote.setText("正在扫描 USB ISP…")
        self.start_job("scan", isp.boot_targets)

    def start_job(self, op, fn):
        self.toggle.setEnabled(False)
        self.pages.widget(2).setEnabled(False)
        self.service.start_job(op, fn)

    def finish_job(self, completed=None):
        if completed is None:
            completed = self.service.results.get()
            self.service.job = None
        op, result, error = completed
        self.pages.widget(2).setEnabled(True)
        self.toggle.setEnabled(True)
        if op == "scan":
            for uid, index in (result or {}).items():
                self.boot.addItem(f"USB ISP  #{index}    /    CH32V307RCT6    /    UID  {uid}", uid)
            self.boot.setCurrentIndex(-1)
            self.bootnote.setText(
                error
                or (
                    f"找到 {len(result)} 个 BOOT 设备，请按 UID 选择"
                    if result
                    else "未找到 BOOT 设备。运行模式的 XHub-Core 不会显示在此处。"
                )
            )
        else:
            if error or op == "flash":
                self.boot.clear()
                self.reset_image()
                self.bootnote.setText("继续操作前请重新刷新 BOOT 设备")
            self.fwinfo.setText(error or result)

    def choose(self):
        if not self.boot.currentData():
            return
        base_dir = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
        path, _ = QFileDialog.getOpenFileName(self, "选择固件", str(base_dir), "固件 (*.bin *.hex)")
        if path:
            self.select_image(Path(path))

    def select_image(self, path, item=None):
        if not self.boot.currentData() or self.service.link or self.service.job:
            return
        self.reset_image()
        try:
            sha = isp.digest(path)
            version.check_named_image(path, sha)
            if item and (sha != item.asset.sha or path.name != item.asset.name):
                raise ValueError("在线固件已变化，请重新下载")
            self.image_hw = item.hardware if item else version.image_board(sha)
            if not self.image_hw:
                self.image_hw = next((f.hardware for f in self.fw_updates.entries.values()
                                      if f.asset.sha == sha), None)
            self.image.setText(str(path))
            self.image_sha = sha
            target = self.image_hw or "未知板号，请确认自定义固件"
            self.fwinfo.setText(f"适配硬件 {target}    SHA256   {sha}")
            self.verify.setEnabled(True)
            self.write_flash.setEnabled(True)
        except Exception as exc:
            self.fwinfo.setText(str(exc))

    def flash(self, op):
        if self.service.read_only or controller_busy():
            self.fwinfo.setText("控制端正在运行，禁止固件操作")
            return
        uid = self.boot.currentData()
        if self.service.job or self.service.link or not uid or not self.image_sha:
            return
        path = Path(self.image.text())
        sha = self.image_sha
        target = self.image_hw or version.image_board(sha)
        if op == "flash" and target:
            board, ok = QInputDialog.getItem(
                self, "核对实物板号", "请选择 PCB 上的实际丝印。BOOT 无法读取板号。",
                ["请选择", "v1.0", "v1.2"], 0, False)
            if not ok:
                return
            if board != target:
                self.fwinfo.setText(f"所选板号与镜像目标 {target} 不匹配，已停止烧录")
                return
        if (
            op == "flash"
            and QMessageBox.question(
                self,
                "确认覆盖固件",
                f"{path.name}\nBOOT UID  {uid}\n镜像目标 {target or '未知，请核实自定义固件'}，确认擦写复位？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        self.fwinfo.setText("正在复核 BOOT 设备与固件，请保持供电…")
        self.start_job(op, lambda: isp.execute(path, sha, uid, op))

    def connect_device(self):
        if self.service.link:
            self.disconnect()
            return
        self.service.connect()
        self.toggle.setText("取消")
        self.status.setText("●   连接中")
        self.feedback.setText("正在识别 XHub-Core")

    def disconnect(self, reason="已断开连接"):
        self.can.actual_rate = 0
        self.can.finish_log()
        for b in self.buses:
            b.enable(False)
            b.actual.setText("未读取")
        self.service.disconnect()
        self.can.log_button.setEnabled(False)
        self.waiting = 0
        self.errors = ""
        self.drops.clear()
        self.queue_info.hide()
        self.rx_info.hide()
        self.toggle.setText("连接设备")
        self.typec.hide()
        self.typec_seen = 0.0
        self.details.setText("XHub-Core   /   USB FS")
        self.status.setText("●   未连接")
        self.status.setStyleSheet("")
        self.fw_updates.refresh()
        self.feedback.setText(reason)
        self.feedback.setToolTip(reason)

    def enqueue(self, packet, ttl_s=0.5):
        self.service.enqueue(packet, ttl_s=ttl_s)

    def configure(self, b=None):
        if self.service.read_only or not self.supported or self.waiting:
            return
        if any(x.pending or x.timer.isActive() for x in self.buses):
            self.feedback.setText("请先停止发送并等待回执")
            return
        try:
            self.enqueue(
                config_packet(b.name, b.rates[b.rate.currentIndex()], b.fmt.currentText()) if b else config_packet()
            )
            self.waiting = clock() + 1
            for x in self.buses:
                x.enable(False)
            self.feedback.setText("正在读取设备配置" if not b else "正在应用配置")
        except (ValueError, RuntimeError, queue.Full) as e:
            self.feedback.setText(str(e) or "队列已满")

    def applied(self, c):
        self.waiting = 0
        if self.can.actual_rate != c.can_rate:
            self.can.load_bits = 0
            self.can.load_window.clear()
        self.can.actual_rate = c.can_rate
        for b, r in zip(self.buses, [c.can_rate, c.serial_rate]):
            if r in b.rates:
                b.rate.setCurrentIndex(b.rates.index(r))
            if not b.can:
                b.fmt.setCurrentText(c.serial_format)
            b.actual.setText(f"当前  {r // 1000} kbit/s" if b.can else f"当前  {r}  {c.serial_format}")
            b.enable(bool(r))
            b.apply.setEnabled(True)
            b.rate.setEnabled(True)
        self.feedback.setText(
            {
                0: "设备配置已回读，重新上电后恢复默认值",
                1: "设备不支持此配置",
                2: "总线忙，请在空闲时重试",
                3: "配置失败，请检查接线与时钟",
            }.get(c.status, "配置错误")
        )

    def monitor_status(self, t, p):
        _, lost, can, baud, fmt, power, tec, rec, period, ident, done, skipped, data, dlc, flags = unpack_status(p)
        name = f"扩展 {ident:08X}" if flags & 1 else f"标准 {ident:03X}"
        value = f"RTR DLC {dlc}" if flags & 2 else data[:dlc].hex(" ").upper()
        if flags > 3 or dlc > 8 or ident > (0x1fffffff if flags & 1 else 0x7ff):
            raise ValueError("周期帧状态异常")
        cfg = config_reply(t, bytes([0]) + p[8:17])
        self.can.actual_rate = can
        self.can.actual.setText(f"当前  {can // 1000} kbit/s" if can else "CAN 未初始化")
        self.rs.actual.setText(f"当前  {baud}  {cfg.serial_format}")
        for b, rate in zip(self.buses, (can, baud)):
            if rate in b.rates:
                b.rate.setCurrentIndex(b.rates.index(rate))
        self.rs.fmt.setCurrentText(cfg.serial_format)
        self.ingest(t, 0x8F, bytes([power]))
        self.errors = f"TEC {tec}  REC {rec}  监测丢弃 {lost}"
        self.queue_info.setText(
            f"硬件周期  {name}  {value}  ·  {period} µs  ·  完成 {done}  ·  跳过 {skipped}"
            if period else f"硬件周期已停止  ·  完成 {done}  ·  跳过 {skipped}")
        self.queue_info.show()

    def ingest(self, t, c, p):
        if self.service.read_only:
            if c == 0x98:
                return self.monitor_status(t, p)
            if c == 0x95:
                self.rs.tx += 1
                return self.rs.record_serial(t, "TX", p, "已入队")
            if c == 0x97:
                m = parse_event(t, 0x91, p)
                kind = ("扩展" if m.extended else "标准") + ("远程" if m.remote else "")
                self.can.tx += 1
                return self.can.record_can(t, "TX", m.arbitration_id, m.data, m.dlc, kind + "·已入队")
            if c == 0x96:
                if len(p) < 3 or p[1] > 7 or p[2] > 8 or len(p) != p[2]+3:
                    raise ValueError("CAN 监测帧异常")
                self.can.tx += 1
                return self.can.record_can(t, "TX", int.from_bytes(p[:2], "little"), p[3:], p[2], "标准·已入队")
            if c not in (0x90, 0x91, 0x8F):
                return
        if c == 0x91:
            m = parse_event(t, c, p)
            self.can.record_can(
                t,
                "RX",
                m.arbitration_id,
                m.data,
                m.dlc,
                ("扩展" if m.extended else "标准") + ("远程" if m.remote else ""),
            )
        elif c == 0x90:
            self.rs.receive(t, p)
        elif c in (0x85, 0x86):
            ack = parse_event(t, c, p)
            (self.rs if c == 0x85 else self.can).ack(t, ack.queued)
        elif c == 0x8E:
            response = parse_event(t, c, p)
            if self.can.hw_reply:
                self.can.hw_reply(response)
        elif c == 0x8A:
            self.applied(config_reply(t, p))
        elif c == 0x82 and len(p) >= 2:
            self.details.setText(version.label(self.service.usb_revision, p[0]))
            self.fw_updates.refresh()
        elif c == 0x8F and self.service.usb_revision in caps.TYPEC:
            reading = parse_event(t, c, p)
            level = {"default": "默认电流", "unattached": "未连接"}.get(
                reading.advertisement, reading.advertisement)
            power = "已使能" if reading.external_enabled else "已关闭"
            fault = " · 故障" if reading.external_fault else ""
            self.typec.setText(f"Type-C 声明档位  {level}    ·    外供 {power}{fault}"
                               f"    ·    PC12={reading.out1}  PD2={reading.out2}")
            self.typec.setToolTip("上游供电能力声明，不代表实际耗电或可用外供电流")
            self.typec_seen = t
            self.typec.show()
        elif c == 0x8C:
            rx = parse_event(t, c, p)
            self.rx_info.setText(
                f"接收队列  {rx.depth}/{rx.capacity}    ·    峰值 {rx.peak}    ·    累计入队 {rx.buffered}    ·    硬件溢出事件 {rx.hw_overruns}"
            )
            self.rx_info.show()
        elif c == 0x8B:
            q = parse_event(t, c, p)
            self.queue_info.setText(
                f"发送队列  {q.pending}/{q.capacity}    ·    峰值 {q.peak}    ·    硬件邮箱 {q.mailboxes}/3    |    发送完成 {q.completed}    ·    拒绝 {q.rejected}    ·    失败 {q.failed}    ·    接收丢弃 {q.rx_dropped}"
            )
            self.queue_info.show()
        elif c == 0x87 and len(p) >= 15:
            self.errors = (
                f"TEC {p[13]}   REC {p[14]}" if self.pages.currentIndex() == 0 else ("发送有丢弃" if p[12] else "")
            )

    def drain_events(self):
        self.service.drain_events(self.ingest, on_error=self.feedback.setText)

    def poll(self):
        completed = self.service.poll_job()
        if completed is not None:
            self.finish_job(completed)
        now = clock()
        l = self.service.link
        if l:
            if self.service.is_disconnected():
                self.disconnect(l.error or "设备已断开")
                return
            if l.online and not self.service.connected:
                self.details.setText("正在识别固件 · USB " + (l.usb_revision or "未知"))
                self.service.connected = True
                self.status.setText("●   已连接")
                self.status.setStyleSheet("color:#30b69a")
                self.toggle.setText("断开连接")
                self.service.supported = self.service.supports_config()
                high_baud = self.service.supports_high_baud()
                for index, baud in enumerate(self.rs.rates):
                    if baud > 2000000:
                        self.rs.rate.model().item(index).setEnabled(high_baud)
                for b in self.buses:
                    b.rate.setCurrentIndex(b.rates.index(500000 if b.can else 115200))
                    b.fmt.setCurrentIndex(0)
                    b.clear()
                    b.note.clear()
                    b.enable(True)
                    b.actual.setText("固定  500 kbit/s" if b.can else "固定  115200  8N1")
                if self.service.read_only:
                    self.status.setText("●   只读监测")
                    self.details.setText(version.label(l.usb_revision, 1))
                    self.feedback.setText("SDK 控制中 · TX 为已入队数据，硬件周期单独统计")
                else:
                    self.service.request_version()
                if self.service.read_only:
                    self.service.supported = False
                elif self.service.supported:
                    self.configure()
                else:
                    self.can.actual_rate = 500000
                    self.feedback.setText("当前固件固定速率，切换波特率需要 S3-dev1")
            if l.online and now >= self.next_stats:
                self.next_stats = now + 1
                self.service.request_stats()
            self.drain_events()
            if l.usb_revision in caps.TYPEC and now - self.typec_seen > 3:
                self.typec.setText("Type-C 声明档位  暂无有效读数")
                self.typec.show()
            if any(b.pending and now - b.pending[0][0] > 1 for b in self.buses):
                self.disconnect("发送回执超时，结果未知。请检查总线后重新连接，未自动重发")
                return
            if self.waiting and now > self.waiting:
                self.disconnect("配置回读超时，请重新连接")
                return
            self.drops.setText(f"{self.errors}    USB 错帧 {l.invalid}    主机丢弃 {l.drops}")
        if now - self.last > 0.095:
            self.last = now
            for b in self.buses:
                b.refresh(now)
                b.empty.setGeometry(b.table.viewport().rect())

    def closeEvent(self, e):
        if self.service.job:
            e.ignore()
            return
        if self.updates.timer.isActive() and self.updates.release:
            self.updates.cancel.set()
            e.ignore()
            return
        self.disconnect()
        super().closeEvent(e)
