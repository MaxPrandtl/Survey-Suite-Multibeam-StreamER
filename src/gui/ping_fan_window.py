"""
PingFanWindow — real-time BTH0 beam depth profile viewer.

Floating QMainWindow with a PyQtGraph PlotWidget.
Polls BathyIPCWorker.latest() at 20 Hz via QTimer and draws
the per-ping cross-section.

X axis: across-track distance in metres (port < 0, starboard > 0)
         computed as slant_range × sin(beam_angle).
         Falls back to beam index (0–255) if no angle data is available.
Y axis: vertical depth in metres (slant_range × cos(beam_angle)), positive
         down — axis is inverted so the sea floor appears downward.
"""

import math

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QMainWindow, QWidget, QVBoxLayout, QLabel

try:
    import pyqtgraph as pg
    _HAS_PG = True
except ImportError:
    _HAS_PG = False


class PingFanWindow(QMainWindow):
    """
    Floating window showing a live ping cross-section from the R2Sonic 2020.

    Usage (from MainWindow):
        self.ping_fan_window = PingFanWindow(bathy_worker=self.bathy_worker)
        self.ping_fan_window.show()
    """

    windowClosed = Signal()  # emitted from closeEvent (safer than destroyed)

    def __init__(self, bathy_worker=None, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self._bathy_worker = bathy_worker
        self._last_ping = -1  # avoid re-drawing same ping
        self._first_data = True  # used to autorange X on first real ping

        self.setWindowTitle("Ping Fan — R2Sonic 2020")
        self.resize(800, 400)

        self._build_ui()

        # 20 Hz poll timer
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(50)  # 50 ms → 20 Hz

    # ── UI construction ────────────────────────────────────────────────────────

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)

        if not _HAS_PG:
            lbl = QLabel("PyQtGraph non disponibile.\nInstallare: pip install pyqtgraph")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet("color: #ff6666; font-size: 14px;")
            layout.addWidget(lbl)
            return

        pg.setConfigOptions(antialias=False, background='k', foreground='w')

        self._plot = pg.PlotWidget()
        self._plot.setLabel('left',   'Profondità (m)')
        self._plot.setLabel('bottom', 'Distanza laterale (m)')
        self._plot.invertY(True)          # depth positive down
        self._plot.showGrid(x=True, y=True, alpha=0.3)
        self._plot.getPlotItem().setTitle('')

        # Disable SI prefix to prevent metres → km auto-conversion
        self._plot.getAxis('left').enableAutoSIPrefix(False)
        self._plot.getAxis('bottom').enableAutoSIPrefix(False)

        # Sensible initial ranges (will autorange once data arrives)
        self._plot.setXRange(-20, 20, padding=0)
        self._plot.setYRange(0, 30, padding=0)

        # Single curve, cyan dots+line
        self._curve = self._plot.plot(
            [], [],
            pen=pg.mkPen(color=(0, 200, 255), width=1),
            symbol='o', symbolSize=3,
            symbolBrush=(0, 200, 255), symbolPen=None,
        )

        # Status label at the bottom
        self._status_lbl = QLabel("In attesa di dati… (surveydriver.exe in esecuzione?)")
        self._status_lbl.setStyleSheet(
            "QLabel { font-size: 10px; color: #888; padding: 1px 4px; }"
        )

        layout.addWidget(self._plot)
        layout.addWidget(self._status_lbl)

    # ── Timer callback ─────────────────────────────────────────────────────────

    def _tick(self):
        if not _HAS_PG:
            return
        if self._bathy_worker is None:
            self._status_lbl.setText("Worker non avviato — premi START nel navigator")
            return

        data = self._bathy_worker.latest()
        if not data:
            self._status_lbl.setText("In attesa di dati… (surveydriver.exe in esecuzione?)")
            return

        ping_num = data.get('ping_number', -1)
        if ping_num == self._last_ping:
            return  # nothing new
        self._last_ping = ping_num

        n      = data.get('n_beams', 0)
        depths = data.get('beam_depths', [])
        angles = data.get('beam_angles', [])  # radians

        if n == 0 or len(depths) == 0:
            return

        # Convert slant range + angle to (across-track metres, vertical depth metres)
        has_angles = len(angles) == n and any(a != 0.0 for a in angles)
        if has_angles:
            x = [depths[i] * math.sin(angles[i]) for i in range(n)]
            y = [depths[i] * math.cos(angles[i]) for i in range(n)]
            self._plot.setLabel('bottom', 'Distanza laterale (m)')
        else:
            x = list(range(n))
            y = list(depths[:n])
            self._plot.setLabel('bottom', 'Beam index')

        self._curve.setData(x, y)

        # On first real ping: autorange to actual swath extent and depth
        if self._first_data and len(x) > 0:
            self._first_data = False
            x_half = max(abs(x[0]), abs(x[-1])) * 1.1 if has_angles else n * 0.55
            self._plot.setXRange(-x_half, x_half, padding=0)
            d_max_first = max(y) if y else 30.0
            self._plot.setYRange(0, d_max_first * 1.5, padding=0)

        # Status line (vertical depth range, not slant range)
        hdg   = data.get('nav_heading', 0.0)
        ss    = data.get('sound_speed', 0.0)
        rng   = data.get('rx_range_m', 0.0)
        d_min = min(y) if y else 0.0
        d_max = max(y) if y else 0.0
        self._status_lbl.setText(
            f"Ping #{ping_num}  |  {n} beams  |  "
            f"depth {d_min:.1f}–{d_max:.1f} m  |  "
            f"range {rng:.1f} m  |  hdg {hdg:.1f}°  |  sv {ss:.0f} m/s"
        )

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    def set_worker(self, worker):
        """Hot-swap the bathy worker (e.g. after MainWindow restarts it)."""
        self._bathy_worker = worker
        self._first_data = True  # re-autorange on next ping

    def closeEvent(self, event):
        self._timer.stop()
        self.windowClosed.emit()
        super().closeEvent(event)
