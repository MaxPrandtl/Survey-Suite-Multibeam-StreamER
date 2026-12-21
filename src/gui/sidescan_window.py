"""
SidescanWindow — TruePix waterfall display.

Layout:
  - Port   side on the LEFT  half (sample index 0 = farthest, n-1 = nadir)
  - Starboard on the RIGHT half (sample index 0 = nadir, n-1 = farthest)
  - New pings appear at the TOP; history scrolls DOWN
  - Log-compressed 16-bit magnitude → 0-255

Update driven by QTimer at 10 Hz.
"""

import math

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QMainWindow, QLabel, QSizePolicy,
                               QVBoxLayout, QHBoxLayout, QSpinBox,
                               QComboBox, QWidget)

_MAX_HISTORY = 400
_MAX_SAMPLES = 4096    # per side — R2Sonic TruePix uses 4032 (must match TruePixIPCWorker)

# ── Palette LUTs ──────────────────────────────────────────────────────────────

def _lut_black_white() -> np.ndarray:
    lut = np.zeros((256, 3), dtype=np.uint8)
    v = np.arange(256, dtype=np.uint8)
    lut[:, 0] = lut[:, 1] = lut[:, 2] = v
    return lut

def _lut_white_black() -> np.ndarray:
    lut = np.zeros((256, 3), dtype=np.uint8)
    v = np.arange(255, -1, -1, dtype=np.uint8)
    lut[:, 0] = lut[:, 1] = lut[:, 2] = v
    return lut

def _lut_blue_yellow() -> np.ndarray:
    lut = np.zeros((256, 3), dtype=np.uint8)
    for i in range(256):
        t = i / 255.0
        if t < 0.5:
            s = t * 2.0
            lut[i] = [0, int(255 * s), int(128 + 127 * s)]
        else:
            s = (t - 0.5) * 2.0
            lut[i] = [int(255 * s), 255, int(255 * (1 - s))]
    return lut

def _lut_blue_yellow_dim() -> np.ndarray:
    return ((_lut_blue_yellow().astype(np.float32)) * 0.65).astype(np.uint8)

def _lut_copper_black() -> np.ndarray:
    lut = np.zeros((256, 3), dtype=np.uint8)
    for i in range(256):
        t = i / 255.0
        lut[i, 0] = int(min(255, t * 1.25 * 255))
        lut[i, 1] = int(t * 0.78 * 255)
        lut[i, 2] = int(t * 0.50 * 255)
    return lut

_PALETTES = {
    "Black-White":     _lut_black_white,
    "White-Black":     _lut_white_black,
    "Blue-Yellow":     _lut_blue_yellow,
    "Blue-Yellow Dim": _lut_blue_yellow_dim,
    "Copper-Black":    _lut_copper_black,
}


class SidescanWindow(QMainWindow):
    """Floating window showing TruePix waterfall from TruePixIPCWorker."""

    def __init__(self, truepix_worker, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SidescanWindow — TruePix")
        self.resize(820, 540)

        self._worker       = truepix_worker
        self._last_ping    = -1
        self._brightness_db = 6    # dB (10^(6/20) ≈ 2×)
        self._contrast      = 20   # 20 = neutral, matches R2Sonic default

        # Waterfall buffer: [history × (2 × samples)]
        self._buf = np.zeros((_MAX_HISTORY, _MAX_SAMPLES * 2), dtype=np.uint8)

        # ── GUI ──────────────────────────────────────────────────────────────
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)

        # Ping info label
        self._info = QLabel("In attesa dati TruePix...")
        self._info.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        layout.addWidget(self._info)

        # Display settings row
        ctrl = QWidget()
        ctrl.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        ctrl_layout = QHBoxLayout(ctrl)
        ctrl_layout.setContentsMargins(0, 0, 0, 0)
        ctrl_layout.setSpacing(6)

        ctrl_layout.addWidget(QLabel("Brightness"))
        self._spin_bright = QSpinBox()
        self._spin_bright.setRange(-10, 40)
        self._spin_bright.setValue(self._brightness_db)
        self._spin_bright.setSuffix(" dB")
        self._spin_bright.setFixedWidth(72)
        self._spin_bright.valueChanged.connect(self._on_brightness_changed)
        ctrl_layout.addWidget(self._spin_bright)

        ctrl_layout.addWidget(QLabel("Contrast"))
        self._spin_contrast = QSpinBox()
        self._spin_contrast.setRange(1, 20)
        self._spin_contrast.setValue(self._contrast)
        self._spin_contrast.setFixedWidth(56)
        self._spin_contrast.valueChanged.connect(self._on_contrast_changed)
        ctrl_layout.addWidget(self._spin_contrast)

        ctrl_layout.addWidget(QLabel("Palette"))
        self._combo_palette = QComboBox()
        for name in _PALETTES:
            self._combo_palette.addItem(name)
        self._combo_palette.setCurrentText("Black-White")
        self._combo_palette.currentTextChanged.connect(self._on_palette_changed)
        ctrl_layout.addWidget(self._combo_palette)

        ctrl_layout.addStretch()
        layout.addWidget(ctrl)

        # Plot
        self._plot = pg.PlotWidget(title="TruePix Waterfall")
        self._plot.setBackground('k')
        self._plot.getAxis('bottom').setLabel("Range bin (port ← nadir → stbd)")
        self._plot.getAxis('left').setLabel("Ping (più recente in alto)")
        self._plot.invertY(True)   # new pings appear at top, history scrolls down
        layout.addWidget(self._plot)

        self._img_item = pg.ImageItem()
        self._plot.addItem(self._img_item)
        self._img_item.setLookupTable(_lut_black_white())

        self._render()
        # Fix PyQtGraph autoscale: set explicit view range matching image extent
        # _buf.T has shape (MAX_SAMPLES*2, MAX_HISTORY) → x: range bins, y: history
        # On first data, _update() calls setXRange again with actual n_samples
        self._plot.setXRange(0, _MAX_SAMPLES * 2, padding=0.01)
        self._plot.setYRange(0, _MAX_HISTORY, padding=0.01)
        self._range_set = False  # updated once on first real ping

        # ── Timer ────────────────────────────────────────────────────────────
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._update)
        self._timer.start()

    # ── Controls slots ────────────────────────────────────────────────────────

    def _on_brightness_changed(self, value: int):
        self._brightness_db = value

    def _on_contrast_changed(self, value: int):
        self._contrast = value

    def _on_palette_changed(self, name: str):
        lut_fn = _PALETTES.get(name)
        if lut_fn:
            self._img_item.setLookupTable(lut_fn())
            # Black background only for dark palettes
            self._plot.setBackground('k' if 'White-Black' not in name else 'w')

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _compress(self, values: list, n: int) -> np.ndarray:
        arr = np.array(values[:n], dtype=np.float32)
        arr = np.log1p(arr) / math.log1p(65535)           # normalize 0-1
        gain = 10.0 ** (self._brightness_db / 20.0)
        arr = (arr * gain * (self._contrast / 20.0)).clip(0.0, 1.0)
        return (arr * 255).astype(np.uint8)

    def _add_ping_row(self, port_mag, stbd_mag, n):
        row = np.zeros(_MAX_SAMPLES * 2, dtype=np.uint8)
        port_arr = self._compress(port_mag, n)
        stbd_arr = self._compress(stbd_mag, n)
        row[:n] = port_arr[::-1]                           # port: far→near left
        row[_MAX_SAMPLES : _MAX_SAMPLES + n] = stbd_arr   # stbd: near→far right
        self._buf = np.roll(self._buf, 1, axis=0)
        self._buf[0] = row

    def _render(self):
        self._img_item.setImage(self._buf.T, autoLevels=False, levels=(0, 255))

    # ── Timer slot ────────────────────────────────────────────────────────────

    def _update(self):
        ping = self._worker.latest()
        if not ping:
            return
        pn = ping.get('ping_number', -1)
        if pn == self._last_ping:
            return
        self._last_ping = pn

        n = ping['n_samples']
        if not self._range_set and n > 0:
            self._plot.setXRange(0, n * 2, padding=0.01)
            self._range_set = True
        self._add_ping_row(ping['port_mag'], ping['stbd_mag'], n)
        self._render()
        self._info.setText(
            f"Ping #{pn}  |  n_samples={n}  "
            f"|  range={ping.get('rx_range_m', 0):.1f} m  "
            f"|  sv={ping.get('sound_speed', 0):.0f} m/s"
        )

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def closeEvent(self, event):
        self._timer.stop()
        super().closeEvent(event)
