"""
AcousticImageWindow — B-scan display of R2Sonic AID0 Acoustic Image data.

Layout:
  - X axis: range bin (0 = nearest, n_bins-1 = farthest)
  - Y axis: beam index (0 = port-most, n_beams-1 = starboard-most)
  - Values: 8-bit (0-255), already scaled by R2Sonic hardware

Updated per ping via QTimer at 10 Hz.
"""

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QMainWindow, QLabel, QSizePolicy,
                               QVBoxLayout, QHBoxLayout, QSpinBox,
                               QComboBox, QWidget)

# ── Palette LUTs ──────────────────────────────────────────────────────────────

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

def _lut_copper_black() -> np.ndarray:
    lut = np.zeros((256, 3), dtype=np.uint8)
    for i in range(256):
        t = i / 255.0
        lut[i, 0] = int(min(255, t * 1.25 * 255))
        lut[i, 1] = int(t * 0.78 * 255)
        lut[i, 2] = int(t * 0.50 * 255)
    return lut

_PALETTES = {
    "Blue-Yellow":     _lut_blue_yellow,
    "Blue-Yellow Dim": _lut_blue_yellow_dim,
    "Black-White":     _lut_black_white,
    "White-Black":     _lut_white_black,
    "Copper-Black":    _lut_copper_black,
}


class AcousticImageWindow(QMainWindow):
    """Floating window showing AID0 Acoustic Image from AcousticIPCWorker."""

    def __init__(self, acoustic_worker, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AcousticImageWindow — R2Sonic AID0")
        self.resize(720, 500)

        self._worker        = acoustic_worker
        self._last_ping     = -1
        self._brightness_db = 0    # dB — AID0 is pre-scaled by hardware, start neutral
        self._contrast      = 20   # 20 = neutral

        # ── GUI ──────────────────────────────────────────────────────────────
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)

        # Ping info label
        self._info = QLabel("In attesa dati AID0...")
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
        self._spin_bright.setRange(-20, 40)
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
        self._combo_palette.setCurrentText("Blue-Yellow")
        self._combo_palette.currentTextChanged.connect(self._on_palette_changed)
        ctrl_layout.addWidget(self._combo_palette)

        ctrl_layout.addStretch()
        layout.addWidget(ctrl)

        # Plot
        self._plot = pg.PlotWidget(title="Acoustic Image (B-scan)")
        self._plot.setBackground('k')
        self._plot.getAxis('bottom').setLabel("Range bin")
        self._plot.getAxis('left').setLabel("Beam (port → stbd)")
        layout.addWidget(self._plot)

        self._img_item = pg.ImageItem()
        self._plot.addItem(self._img_item)
        self._img_item.setLookupTable(_lut_blue_yellow())
        # Fix PyQtGraph autoscale: set explicit view range (updated on first ping)
        self._plot.setXRange(0, 200, padding=0.01)   # n_bins ≤ 200
        self._plot.setYRange(0, 256, padding=0.01)   # n_beams ≤ 256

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
            self._plot.setBackground('k' if 'White-Black' not in name else 'w')

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _apply_display(self, img: np.ndarray) -> np.ndarray:
        """Apply brightness/contrast to 8-bit image from hardware."""
        gain = 10.0 ** (self._brightness_db / 20.0)
        out = (img.astype(np.float32) * gain * (self._contrast / 20.0)).clip(0, 255)
        return out.astype(np.uint8)

    # ── Timer slot ────────────────────────────────────────────────────────────

    def _update(self):
        ping = self._worker.latest()
        if not ping:
            return
        pn = ping.get('ping_number', -1)
        if pn == self._last_ping:
            return
        self._last_ping = pn

        img: np.ndarray = ping.get('image')  # shape (n_beams, n_bins), uint8
        if img is None or img.size == 0:
            return

        img_adj = self._apply_display(img)
        # ImageItem expects [x, y]: img is [beams, bins] → transpose
        self._img_item.setImage(img_adj.T, autoLevels=False, levels=(0, 255))

        n_beams = ping['n_beams']
        n_bins  = ping['n_bins']
        self._info.setText(
            f"Ping #{pn}  |  {n_beams} beams × {n_bins} bins  "
            f"|  range={ping.get('rx_range_m', 0):.1f} m  "
            f"|  sv={ping.get('sound_speed', 0):.0f} m/s"
        )

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def closeEvent(self, event):
        self._timer.stop()
        super().closeEvent(event)
