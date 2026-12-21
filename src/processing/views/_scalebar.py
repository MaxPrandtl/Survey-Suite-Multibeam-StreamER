"""
_scalebar.py — dynamic zoom scale bar overlaid on a GLViewWidget.

Draws a horizontal bar at the bottom-left whose label shows the real-world length
it represents at the current camera distance, updating as you zoom/pan.
The metric is approximate (perspective → scale varies with depth) but gives a
good reference of "how many metres am I looking at".
"""

import math
from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter, QColor, QPen, QFont
from PySide6.QtCore import Qt, QTimer


def _nice(x):
    """Round x down to a 1/2/5 × 10^k 'nice' number."""
    if x <= 0 or not math.isfinite(x):
        return 0.0
    p = 10 ** math.floor(math.log10(x))
    f = x / p
    return (1 if f < 1.5 else 2 if f < 3.5 else 5 if f < 7.5 else 10) * p


class ScaleBarOverlay(QWidget):
    """Transparent overlay child of a GLViewWidget that paints a zoom scale bar."""

    def __init__(self, view):
        super().__init__(view)
        self._view = view
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._meters = 0.0
        self._bar_px = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(200)

    def _tick(self):
        v = self._view
        try:
            self.setGeometry(v.rect())
            dist = float(v.opts.get("distance", 1.0))
            fov = float(v.opts.get("fov", 60.0))
            hpx = max(1, v.height())
        except Exception:
            return
        # Visible world height at the focal plane, then metres-per-pixel
        meters_h = 2.0 * dist * math.tan(math.radians(fov) / 2.0)
        mpp = meters_h / hpx
        if mpp <= 0 or not math.isfinite(mpp):
            return
        target_px = 130
        self._meters = _nice(target_px * mpp)
        self._bar_px = (self._meters / mpp) if mpp > 0 else 0.0
        self.update()

    def paintEvent(self, _ev):
        if self._bar_px <= 2 or self._meters <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        m = 14
        y = self.height() - m
        x0 = m
        x1 = m + self._bar_px
        pen = QPen(QColor(255, 255, 255, 230)); pen.setWidth(2)
        p.setPen(pen)
        p.drawLine(int(x0), int(y), int(x1), int(y))
        p.drawLine(int(x0), int(y - 6), int(x0), int(y))
        p.drawLine(int(x1), int(y - 6), int(x1), int(y))
        if self._meters >= 1000:
            label = f"{self._meters / 1000:g} km"
        else:
            label = f"{self._meters:g} m"
        f = QFont(); f.setPointSize(9); f.setBold(True); p.setFont(f)
        # text shadow for readability over any background
        p.setPen(QColor(0, 0, 0, 180))
        p.drawText(int(x0 + 1), int(y - 7), label)
        p.setPen(QColor(255, 255, 255, 235))
        p.drawText(int(x0), int(y - 8), label)
        p.end()
