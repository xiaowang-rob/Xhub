"""Theme management (PySide6-Fluent-Widgets with graceful fallback) and UI helpers."""
from PySide6.QtCore import Qt, QByteArray
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

try:
    from qfluentwidgets import Theme, setTheme, setThemeColor
    HAS_FLUENT_WIDGETS = True
except Exception:
    Theme = None
    setTheme = None
    setThemeColor = None
    HAS_FLUENT_WIDGETS = False


def label(text: str, kind: str = "") -> QLabel:
    w = QLabel(text)
    w.setObjectName(kind)
    return w


def btn(text: str, callback=None, kind: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    if callback:
        b.clicked.connect(callback)
    return b


def combo(items) -> QComboBox:
    c = QComboBox()
    c.addItems(list(items))
    return c


def row(*items) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(9)
    for item in items:
        if item is None:
            lay.addStretch()
        else:
            lay.addWidget(item)
    return lay


def panel(pad: int = 16):
    w = QFrame()
    w.setObjectName("panel")
    lay = QVBoxLayout(w)
    lay.setContentsMargins(pad, pad, pad, pad)
    lay.setSpacing(12)
    return w, lay


def icon(path: str, color: str = "#92bfff") -> QIcon:
    pic = QPixmap(48, 48)
    pic.fill(Qt.transparent)
    painter = QPainter(pic)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        f'<path stroke="{color}" stroke-width="1.8" fill="none" '
        f'stroke-linejoin="round" stroke-linecap="round" d="{path}"/></svg>'
    )
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    pic.setDevicePixelRatio(2)
    return QIcon(pic)


def palette(dark: bool) -> dict:
    if dark:
        return dict(
            bg="#16191f",
            side="#1b1f26",
            card="#20252e",
            field="#191d24",
            stroke="#353d49",
            fg="#edf2fc",
            sub="#a3afc1",
            active="#253e5b",
            hover="#303b4b",
            accent="#4f9cf9",
            primary_fg="#091b30",
            curve_a="#4f9cf9",
            curve_b="#32b89c",
        )
    return dict(
        bg="#f2f4f8",
        side="#f8f9fc",
        card="#ffffff",
        field="#f5f7fa",
        stroke="#dce2ea",
        fg="#192637",
        sub="#556577",
        active="#dfedfe",
        hover="#ebf1fa",
        accent="#266ac6",
        primary_fg="#ffffff",
        curve_a="#266ac6",
        curve_b="#1f9d82",
    )


def apply_theme(window, dark: bool) -> None:
    p = palette(dark)
    if HAS_FLUENT_WIDGETS and setTheme is not None:
        setTheme(Theme.DARK if dark else Theme.LIGHT)
        if setThemeColor is not None:
            setThemeColor(p["accent"])
    window.setStyleSheet(
        f"""
        QWidget {{color:{p['fg']};font-family:'Microsoft YaHei UI';font-size:13px;}}
        QDialog,QMainWindow,QStackedWidget {{background:{p['bg']};}}
        QFrame#rail {{background:{p['side']};border-right:1px solid {p['stroke']};}}
        QFrame#panel {{background:{p['card']};border:1px solid {p['stroke']};border-radius:10px;}}
        QLabel#muted {{color:{p['sub']};}}
        QLabel#title,QLabel#brand {{font-size:23px;font-weight:650;}}
        QLabel#brand {{color:{p['accent']};}}
        QLabel#section {{font-weight:600;font-size:16px;}}
        QPushButton,QComboBox,QLineEdit,QSpinBox {{background:{p['field']};border:1px solid {p['stroke']};border-radius:6px;min-height:32px;padding:0 11px;}}
        QLineEdit,QSpinBox {{selection-background-color:#346aa6;}}
        QLineEdit:focus,QComboBox:focus {{border-color:{p['accent']};}}
        QComboBox QAbstractItemView {{background:{p['card']};color:{p['fg']};selection-background-color:{p['active']};}}
        QPushButton:hover,QComboBox:hover {{background:{p['hover']};}}
        QPushButton#nav {{background:transparent;border:0;text-align:left;min-height:42px;font-size:14px;}}
        QPushButton#nav:hover {{background:{p['hover']};}}
        QPushButton#nav:checked,QPushButton:checked {{background:{p['active']};border-left:3px solid {p['accent']};color:{p['fg']};}}
        QPushButton#primary {{background:{p['accent']};color:{p['primary_fg']};border:none;font-weight:600;padding:0 20px;}}
        QPushButton#primary:hover {{background:#71adf7;}}
        QPushButton:disabled,QPushButton#primary:disabled,QLineEdit:disabled,QComboBox:disabled,QSpinBox:disabled {{background:{p['side']};color:{p['sub']};}}
        QTableView {{background:{p['field']};alternate-background-color:{p['side']};border:1px solid {p['stroke']};border-radius:6px;selection-background-color:{p['active']};selection-color:{p['fg']};font-family:Consolas,'Microsoft YaHei UI';font-size:14px;}}
        QHeaderView::section {{background:{p['hover']};padding:8px 2px;color:{p['sub']};border:none;}}
        QTableCornerButton::section,QDialog {{background:{p['card']};}}
        QToolTip {{background:{p['card']};color:{p['fg']};border:1px solid {p['stroke']};}}
        """
    )
