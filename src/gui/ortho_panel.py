"""
ortho_panel.py — dockable side panel listing the loaded orthomosaic layers.

One row per orthomosaic: visibility checkbox, name, opacity slider, remove button.
The panel is pure UI: it emits signals and the MainWindow drives the tile servers
and the map. It does not know about rasterio or Leaflet.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSlider, QCheckBox,
    QPushButton, QScrollArea, QSizePolicy,
)


class _OrthoRow(QWidget):
    """A single orthomosaic layer row."""

    opacityChanged    = Signal(int, float)   # id, opacity 0-1
    visibilityChanged = Signal(int, bool)    # id, visible
    removeRequested   = Signal(int)          # id

    def __init__(self, layer_id: int, name: str, opacity: float = 0.8, parent=None):
        super().__init__(parent)
        self._id = layer_id

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 4, 6, 4)
        root.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(6)
        self._chk = QCheckBox()
        self._chk.setChecked(True)
        self._chk.setToolTip("Mostra / nascondi questo layer")
        self._chk.toggled.connect(lambda v: self.visibilityChanged.emit(self._id, bool(v)))
        top.addWidget(self._chk)

        self._lbl = QLabel(name)
        self._lbl.setToolTip(name)
        self._lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._lbl.setStyleSheet("font-weight: 600;")
        top.addWidget(self._lbl, stretch=1)

        self._btn_rm = QPushButton("✕")
        self._btn_rm.setFixedWidth(26)
        self._btn_rm.setToolTip("Rimuovi questo ortomosaico")
        self._btn_rm.clicked.connect(lambda: self.removeRequested.emit(self._id))
        top.addWidget(self._btn_rm)
        root.addLayout(top)

        bot = QHBoxLayout()
        bot.setSpacing(6)
        self._slider = QSlider(Qt.Horizontal)
        self._slider.setRange(0, 100)
        self._slider.setValue(int(round(opacity * 100)))
        self._slider.valueChanged.connect(self._on_slider)
        bot.addWidget(self._slider, stretch=1)
        self._pct = QLabel(f"{int(round(opacity * 100))}%")
        self._pct.setFixedWidth(40)
        self._pct.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        bot.addWidget(self._pct)
        root.addLayout(bot)

    def _on_slider(self, value: int):
        self._pct.setText(f"{value}%")
        self.opacityChanged.emit(self._id, value / 100.0)

    def set_name(self, name: str):
        self._lbl.setText(name)
        self._lbl.setToolTip(name)


class OrthoPanel(QWidget):
    """Content widget for the 'Ortomosaici' dock."""

    addRequested      = Signal()
    removeRequested   = Signal(int)
    opacityChanged    = Signal(int, float)
    visibilityChanged = Signal(int, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows = {}   # id -> _OrthoRow

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        btn_add = QPushButton("＋  Aggiungi ortomosaico…")
        btn_add.clicked.connect(self.addRequested.emit)
        root.addWidget(btn_add)

        # Scrollable list of layer rows
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        self._list = QVBoxLayout(inner)
        self._list.setContentsMargins(0, 0, 0, 0)
        self._list.setSpacing(4)
        self._list.addStretch()
        self._scroll.setWidget(inner)
        root.addWidget(self._scroll, stretch=1)

        self._empty = QLabel("Nessun ortomosaico caricato.")
        self._empty.setAlignment(Qt.AlignCenter)
        self._empty.setWordWrap(True)
        self._empty.setStyleSheet("color: #888; font-size: 11px; padding: 10px;")
        root.addWidget(self._empty)

    # ── API used by MainWindow ──────────────────────────────────────────────
    def add_layer(self, layer_id: int, name: str, opacity: float = 0.8):
        row = _OrthoRow(layer_id, name, opacity)
        row.opacityChanged.connect(self.opacityChanged.emit)
        row.visibilityChanged.connect(self.visibilityChanged.emit)
        row.removeRequested.connect(self.removeRequested.emit)
        # Insert above the trailing stretch (last item in the layout).
        self._list.insertWidget(self._list.count() - 1, row)
        self._rows[layer_id] = row
        self._empty.setVisible(False)

    def remove_layer(self, layer_id: int):
        row = self._rows.pop(layer_id, None)
        if row is not None:
            self._list.removeWidget(row)
            row.deleteLater()
        self._empty.setVisible(not self._rows)

    def clear(self):
        for lid in list(self._rows.keys()):
            self.remove_layer(lid)
