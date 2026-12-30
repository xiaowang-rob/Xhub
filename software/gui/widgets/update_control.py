"""Nonblocking GitHub check and opt-in portable upgrade."""
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError

from PySide6.QtCore import QFile, QSettings, QStandardPaths, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from gui.services import updates
from gui.theme import btn
from xhub_version import V


def self_test(path):
    result = subprocess.run([str(path), "--self-test"], cwd=path.parent, timeout=60,
                            env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1", "QT_QPA_PLATFORM": "offscreen"})
    if result.returncode:
        raise RuntimeError("新版自检未通过")


class UpdateControl:
    def __init__(self, window):
        self.window = window
        self.button = btn("检查工具更新", self.clicked, "nav")
        self.button.setToolTip("从 GitHub 检查 Xhub-tool 和配套固件")
        self.results = queue.Queue()
        self.timer = QTimer(window)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.poll)
        self.cancel = threading.Event()
        self.release = self.ready = None
        self.manual = False
        self.portable = sys.platform == "win32" and getattr(sys, "frozen", False)

    def automatic(self):
        if not self.portable or self.timer.isActive() or self.release:
            return
        settings = QSettings("XHub", "Xhub-tool")
        now = int(time.time())
        if 0 <= now - settings.value("lastCheck", 0, type=int) < 86400:
            return
        settings.setValue("lastCheck", now)
        self.start_check(False)

    def background(self, action):
        def run():
            try:
                self.results.put(("done", action()))
            except HTTPError as exc:
                self.results.put(("error", f"GitHub HTTP {exc.code}，请稍后重试"))
            except Exception as exc:
                self.results.put(("error", str(exc)[:180]))
        self.cancel.clear()
        self.timer.start()
        threading.Thread(target=run, daemon=True).start()

    def start_check(self, manual):
        self.manual = manual
        self.button.setText("正在检查…")
        self.background(lambda: updates.check(V["tool"]))

    def busy(self):
        return bool(self.window.job or self.window.link or self.window.can.capture)

    def clicked(self):
        if self.timer.isActive():
            if self.release:
                self.cancel.set()
                self.button.setText("取消中…")
            else:
                self.manual = True
            return
        if self.ready:
            self.launch()
        elif self.release:
            self.offer()
        else:
            self.start_check(True)

    def offer(self):
        if not self.portable:
            QDesktopServices.openUrl(QUrl(updates.RELEASES + "/tag/" + self.release.tag))
            return
        if self.busy():
            QMessageBox.information(self.window, "有新版本", "请先结束固件操作、停止记录并断开本工具的设备连接。")
            return
        r = self.release
        answer = QMessageBox.question(
            self.window, "更新 Xhub-tool",
            f"{V['tool']}  →  {r.tag}    ·    {r.size / 1048576:.1f} MB\n\n"
            "从 GitHub 下载并校验后在本机用户目录安装，启动新版并关闭当前窗口。\n"
            "旧版保留，配套固件需另行选择 BOOT 设备烧录。\n\n继续升级？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes or self.busy():
            return
        root = Path(os.environ["LOCALAPPDATA"]) / "XHub" / "releases"
        self.button.setText("取消下载 0%")
        self.manual = True
        self.background(lambda: updates.install(r, root, lambda n: self.results.put(("progress", n)), self.cancel, self_test))

    def poll(self):
        while not self.results.empty():
            kind, value = self.results.get_nowait()
            if kind == "progress":
                if not self.cancel.is_set():
                    self.button.setText(f"取消下载 {value}%" if value < 100 else "正在校验…")
                continue
            self.timer.stop()
            self.button.setText("检查更新")
            if kind == "error":
                self.release = None
                self.button.setToolTip(value)
                if self.manual:
                    QMessageBox.warning(self.window, "更新未完成", value + "\n当前版本已保留。")
            elif isinstance(value, Path):
                self.ready = value
                self.button.setText("启动新版")
                if not self.cancel.is_set():
                    self.launch()
            elif value:
                self.release = value
                self.button.setText(f"更新至 {value.tag}")
                if self.manual:
                    self.offer()
            elif self.manual:
                QMessageBox.information(self.window, "检查更新", f"当前版本 {V['tool']}，暂无更新。")
            return

    def launch(self):
        if self.busy():
            QMessageBox.information(self.window, "新版已就绪", "请断开设备并结束固件操作，再点击「启动新版」。")
            return
        path = self.ready
        try:
            subprocess.Popen([str(path)], cwd=path.parent,
                             env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
        except OSError as exc:
            QMessageBox.warning(self.window, "无法启动新版", str(exc))
            return
        programs = QStandardPaths.writableLocation(QStandardPaths.ApplicationsLocation)
        if programs:
            shortcut = Path(programs) / (path.stem + ".lnk")
            if not shortcut.exists():
                QFile.link(str(path), str(shortcut))
        self.window.close()
