"""Read-only release lookup and download. Only the ISP page can initiate a flash."""
from pathlib import Path
import queue
import threading

from PySide6.QtCore import QTimer, Qt

from gui.services import firmware as fw, updates
from gui.theme import btn, combo, label, panel, row


class FirmwareUpdates:
    def __init__(self, window, layout):
        self.window = window
        self.entries = {}
        self.results = queue.Queue()
        self.timer = QTimer(window)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.poll)
        self.auto = False
        self.checked = False
        self.error = ""
        card, box = panel(14)
        self.board = combo(["选择板号", "v1.0", "v1.2"])
        self.board.currentIndexChanged.connect(self.board_changed)
        self.status = label("连接运行设备可比较版本，BOOT 模式请按 PCB 丝印选板", "muted")
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.check_button = btn("检查固件更新", self.check)
        self.download = btn("下载固件", self.obtain)
        self.download.setEnabled(False)
        box.addLayout(row(label("在线固件", "section"), self.board, None, self.check_button, self.download))
        box.addWidget(self.status)
        layout.addWidget(card)

    def board_changed(self):
        if self.window.image_hw:
            self.window.reset_image()
        self.refresh()

    def current(self):
        link = self.window.link
        if link and link.online:
            return fw.running(link.usb_revision, link.protocol, self.entries)

    def enter(self):
        self.refresh()
        if self.auto and not self.checked:
            self.check()

    def refresh(self):
        active = self.current()
        if active:
            self.board.blockSignals(True)
            self.board.setCurrentText(active[0])
            self.board.blockSignals(False)
        busy = self.timer.isActive()
        self.board.setEnabled(not active and not busy)
        self.check_button.setEnabled(not busy)
        self.download.setEnabled(False)
        if busy:
            return
        item = self.entries.get(self.board.currentText())
        self.download.setText("下载固件")
        text = f"当前 {active[1]}" if active else "当前版本未知"
        if self.error:
            text += "    ·    " + self.error
        elif item:
            text += f"    ·    GitHub 最新 {item.version}"
            if active:
                current = updates.version(active[1])
                latest = updates.version(item.version)
                text += "    ·    有更新" if current < latest else "    ·    已是最新" if current == latest else "    ·    当前版本更新"
                if current > latest:
                    self.status.setText(text)
                    return
            else:
                text += "    ·    请按实物丝印确认板号"
            path = self.path(item)
            if path.is_file():
                self.download.setText("使用已下载固件")
                self.download.setToolTip(str(path))
            else:
                self.download.setToolTip(item.asset.name)
            self.download.setEnabled(True)
        elif not self.board.currentIndex():
            text += "    ·    请按 PCB 丝印选择板号" if self.entries else "    ·    连接运行设备或按 PCB 丝印选板"
        self.status.setText(text)

    def root(self):
        return Path.home() / ".cache" / "xhub" / "firmware"

    def path(self, item):
        return self.root() / item.hardware / item.asset.sha / item.asset.name

    def start(self, action, message, item=None):
        def run():
            try:
                self.results.put((item, action(), ""))
            except Exception as exc:
                self.results.put((item, None, str(exc)[:120]))
        self.error = ""
        self.timer.start()
        self.refresh()
        self.status.setText(message)
        threading.Thread(target=run, daemon=True).start()

    def check(self):
        if self.timer.isActive():
            return
        self.checked = True
        self.start(fw.check, "正在从 GitHub 获取正式版固件清单…")

    def obtain(self):
        item = self.entries.get(self.board.currentText())
        if not item or not self.download.isEnabled():
            return
        path = self.path(item)
        self.selection = (self.window.boot.currentData(), self.window.image.text())
        root = self.root()

        def obtain_image():
            if path.is_file() and updates.digest(path) == item.asset.sha:
                return path
            return fw.cache(item, root)

        self.start(obtain_image, "正在下载并校验 " + item.asset.name, item)

    def poll(self):
        try:
            item, result, error = self.results.get_nowait()
        except queue.Empty:
            return
        self.timer.stop()
        if error:
            self.error = "在线更新失败，可重试或浏览本地固件    " + error
            if item is None:
                self.entries = {}
        elif item is None:
            self.entries = result
        self.refresh()
        if not item or error:
            return
        w = self.window
        if (w.boot.currentData() and self.selection == (w.boot.currentData(), w.image.text())
                and not w.link and not w.job and w.pages.currentIndex() == 2
                and item.hardware == self.board.currentText() and not w.service.read_only):
            w.select_image(result, item)
        else:
            self.status.setText(f"{item.version} 已校验。进入 BOOT 选设备后，点「使用已下载固件」。")
