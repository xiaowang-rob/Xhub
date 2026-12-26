"""Real-time bus telemetry waveform widget backed by pyqtgraph and fixed ring buffers."""
from collections import deque
from PySide6.QtWidgets import QVBoxLayout, QWidget

from gui.theme import label, palette

try:
    import pyqtgraph as pg
    HAS_PYQTGRAPH = True
except Exception:
    pg = None
    HAS_PYQTGRAPH = False


class BusRatePlot(QWidget):
    """Decoupled fixed-capacity telemetry plot for CAN fps/load or RS485 throughput."""

    def __init__(self, can: bool, capacity: int = 120, parent=None):
        super().__init__(parent)
        self.can = can
        self.capacity = capacity
        self._times = deque(maxlen=capacity)
        self._rates = deque(maxlen=capacity)
        self._loads = deque(maxlen=capacity)
        self._t0 = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.setFixedHeight(132)

        self.plot = None
        self.rate_curve = None
        self.load_curve = None
        self._fallback = None

        if HAS_PYQTGRAPH and pg is not None:
            self.plot = pg.PlotWidget()
            self.plot.setMouseEnabled(x=False, y=False)
            self.plot.setMenuEnabled(False)
            self.plot.hideButtons()
            self.plot.showGrid(x=True, y=True, alpha=0.18)
            self.plot.setLabel("left", "帧/s" if can else "KB/s")
            self.plot.setLabel("bottom", "时间", units="s")
            p = palette(True)
            self.plot.setBackground(p["field"])
            self.rate_curve = self.plot.plot([], [], pen=pg.mkPen(p["curve_a"], width=2))
            if can:
                self.load_curve = self.plot.plot([], [], pen=pg.mkPen(p["curve_b"], width=1.6))
            lay.addWidget(self.plot)
        else:
            self._fallback = label("未安装 pyqtgraph，波形监控已降级为文字统计", "muted")
            lay.addWidget(self._fallback)

    def apply_theme(self, dark: bool) -> None:
        if not self.plot or pg is None:
            return
        p = palette(dark)
        self.plot.setBackground(p["field"])
        for axis in ("left", "bottom"):
            ax = self.plot.getAxis(axis)
            ax.setPen(p["stroke"])
            ax.setTextPen(p["sub"])
        if self.rate_curve is not None:
            self.rate_curve.setPen(pg.mkPen(p["curve_a"], width=2))
        if self.load_curve is not None:
            self.load_curve.setPen(pg.mkPen(p["curve_b"], width=1.6))

    def clear(self) -> None:
        self._times.clear()
        self._rates.clear()
        self._loads.clear()
        self._t0 = None
        if self.rate_curve is not None:
            self.rate_curve.setData([], [])
        if self.load_curve is not None:
            self.load_curve.setData([], [])

    def push(self, timestamp: float, rate_value: float, load_pct: float = 0.0) -> None:
        if self._t0 is None:
            self._t0 = timestamp
        rel = max(0.0, timestamp - self._t0)
        self._times.append(rel)
        self._rates.append(float(rate_value))
        self._loads.append(float(load_pct))
        if self.rate_curve is not None:
            xs = list(self._times)
            self.rate_curve.setData(xs, list(self._rates))
            if self.load_curve is not None:
                self.load_curve.setData(xs, list(self._loads))

    @property
    def sample_count(self) -> int:
        return len(self._times)
