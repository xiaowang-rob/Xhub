"""Firmware ISP flashing and verification page builder."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QLineEdit, QVBoxLayout, QWidget

from gui.widgets.firmware_updates import FirmwareUpdates
from gui.theme import btn, label, panel, row


def build_firmware_page(window) -> QWidget:
    page = QWidget()
    root = QVBoxLayout(page)
    root.setContentsMargins(0, 0, 0, 0)
    root.addWidget(label("固件", "title"))
    window.fw_updates = FirmwareUpdates(window, root)

    w, l = panel(14)
    root.addWidget(w)
    l.addWidget(label("1    选择 BOOT 设备", "section"))
    l.addWidget(label("按住 BOOT 重新上电后松开，再刷新列表。这里只列出兼容的 CH32V307RCT6 USB ISP 设备。", "muted"))
    window.boot = QComboBox()
    window.boot.setPlaceholderText("请选择 BOOT 设备")
    window.boot.currentIndexChanged.connect(window.reset_image)
    window.scan = btn("刷新设备", window.scan_boot)
    window.release = btn("断开运行连接", window.release_link)
    window.release.hide()
    line = row()
    line.addWidget(window.boot, 1)
    line.addWidget(window.release)
    line.addWidget(window.scan)
    l.addLayout(line)
    window.bootnote = label("等待扫描", "muted")
    window.bootnote.setWordWrap(True)
    l.addWidget(window.bootnote)

    root.addSpacing(10)
    w, l = panel(14)
    root.addWidget(w)
    l.addWidget(label("2    选择固件", "section"))
    window.image = QLineEdit()
    window.image.setReadOnly(True)
    window.image.setPlaceholderText("选择与板号匹配的 BIN 或 HEX 文件")
    window.pick = btn("浏览…", window.choose)
    line = row()
    line.addWidget(window.image, 1)
    line.addWidget(window.pick)
    l.addLayout(line)
    window.fwinfo = label("", "muted")
    window.fwinfo.setTextFormat(Qt.PlainText)
    window.fwinfo.setWordWrap(True)
    l.addWidget(window.fwinfo)
    window.verify = btn("仅校验", lambda: window.flash("verify"))
    window.write_flash = btn("烧录并复位", lambda: window.flash("flash"), "primary")
    l.addLayout(row(label("烧录会覆盖现有固件。操作期间请勿插拔 USB 设备。", "muted"), None, window.verify, window.write_flash))
    window.reset_image()
    root.addStretch()
    return page
