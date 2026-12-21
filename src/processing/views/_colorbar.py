"""
_colorbar.py — small depth colour-legend widget shared by Point Cloud and Grid tabs.

Vertical bar: shallow (vmin) at the top, deep (vmax) at the bottom, using the same
matplotlib colormap as the 3D surface so colours match 1:1.
"""

import numpy as np
from PySide6.QtWidgets import QWidget, QSizePolicy
from PySide6.QtGui import QPainter, QColor, QFont
from PySide6.QtCore import Qt, QRectF

try:
    import matplotlib as _mpl
    _HAS_MPL = True
except ImportError:
    _HAS_MPL = False


class DepthColorbar(QWidget):
    """Compact vertical depth colour legend (colour → metres)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._vmin = 0.0
        self._vmax = 1.0
        self._cmap = "jet_r"
        self._datum = "MSL"
        self.setMinimumHeight(140)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def set_range(self, vmin: float, vmax: float, cmap_name: str, datum: str = "MSL"):
        self._vmin = float(vmin)
        self._vmax = float(vmax)
        self._cmap = cmap_name
        self._datum = datum
        self.update()

    def _colors(self, n):
        ts = np.linspace(0.0, 1.0, n)
        if _HAS_MPL:
            cmap = (_mpl.colormaps[self._cmap] if hasattr(_mpl, "colormaps")
                    else _mpl.cm.get_cmap(self._cmap))
            return (cmap(ts)[:, :3] * 255).astype(np.uint8)
        # fallback blue→red
        return np.column_stack([(ts * 255), np.zeros(n), (1 - ts) * 255]).astype(np.uint8)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()

        p.setPen(QColor("#ddd"))
        f = QFont(); f.setPointSize(8); p.setFont(f)
        p.drawText(QRectF(0, 0, w, 14), Qt.AlignLeft | Qt.AlignVCenter,
                   f"Profondità ({self._datum})")

        bar_x, bar_w = 6, 18
        bar_top, bar_h = 18, h - 26
        n = 128
        cols = self._colors(n)
        for i in range(n):
            y0 = bar_top + (i / n) * bar_h
            y1 = bar_top + ((i + 1) / n) * bar_h
            c = cols[i]
            p.fillRect(QRectF(bar_x, y0, bar_w, y1 - y0 + 1.0),
                       QColor(int(c[0]), int(c[1]), int(c[2])))
        p.setPen(QColor("#888"))
        p.drawRect(QRectF(bar_x, bar_top, bar_w, bar_h))

        p.setPen(QColor("#ddd"))
        tx = bar_x + bar_w + 6
        mid = (self._vmin + self._vmax) / 2.0
        for frac, val in ((0.0, self._vmin), (0.5, mid), (1.0, self._vmax)):
            y = bar_top + frac * bar_h
            p.drawLine(int(bar_x + bar_w), int(y), int(bar_x + bar_w + 4), int(y))
            p.drawText(QRectF(tx, y - 7, w - tx, 14),
                       Qt.AlignLeft | Qt.AlignVCenter, f"{val:.2f} m")
        p.end()
