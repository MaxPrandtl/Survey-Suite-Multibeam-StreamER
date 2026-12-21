"""
suite_window.py  —  ProcessingSuite main window.

Five-tab workflow (Qimera-inspired):
  1. Missione     — open file, HDF5/RAW overview, mini trajectory
  2. Configurazione — lever arm XYZ, stab flag, beam filters
  3. Point Cloud  — PyQtGraph GL scatter of georeferenced soundings + trajectory
  4. Griglia      — gridded bathymetric surface + trajectory
  5. Export       — GeoTIFF, XYZ point cloud

Architecture:
  - This window is a standalone process (launched by Navigator via Popen DETACHED).
  - C++ analyzer.exe handles heavy processing (RAW path); Python handles HDF5 quick-look.
  - Shared state is held in ProcessingState and passed to each tab.
"""

import os
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
from PySide6.QtCore import Qt, Signal, QObject
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QLabel, QPushButton, QStatusBar,
    QToolBar, QFileDialog, QSizePolicy, QFrame,
)

from .views.tab_mission    import TabMission
from .views.tab_config     import TabConfig
from .views.tab_pointcloud import TabPointCloud
from .views.tab_grid       import TabGrid
from .views.tab_export     import TabExport


# ── Shared state passed to all tabs ──────────────────────────────────────────

@dataclass
class ProcessingState:
    """Central state object shared across all tabs via reference."""

    # Source file
    file_path:  str = ""          # first file (for metadata preview / has_file)
    file_type:  str = ""          # "hdf5" or "raw"
    file_paths: list = field(default_factory=list)   # all HDF5 parts, in order

    # Raw HDF5 data (loaded by TabMission)
    nav_timestamps: Optional[np.ndarray] = None   # float64, Unix s
    nav_lat:        Optional[np.ndarray] = None   # float64, decimal deg
    nav_lon:        Optional[np.ndarray] = None   # float64, decimal deg
    nav_heading:    Optional[np.ndarray] = None   # float32, deg
    nav_roll:       Optional[np.ndarray] = None   # float32, deg
    nav_pitch:      Optional[np.ndarray] = None   # float32, deg
    nav_depth:      Optional[np.ndarray] = None   # float32, m (positive down, pressure)
    nav_altitude:   Optional[np.ndarray] = None   # float32, m (positive up, INS Position)
    ping_timestamps:    Optional[np.ndarray] = None
    beam_angles_rad:    Optional[np.ndarray] = None   # [n_pings × n_beams]
    beam_slant_m:       Optional[np.ndarray] = None   # [n_pings × n_beams]
    beam_quality:       Optional[np.ndarray] = None   # [n_pings × n_beams] uint8
    n_points_per_ping:  Optional[np.ndarray] = None   # [n_pings] int32
    sound_speed_mps:    Optional[np.ndarray] = None   # [n_pings] float32

    # Processing config (set by TabConfig)
    lever_x_m:    float = 0.0   # forward positive
    lever_y_m:    float = 0.0   # starboard positive
    lever_z_m:    float = 0.0   # down positive
    stab_flag:    str   = "stabilized"  # "stabilized" | "unstabilized"
    max_angle_deg: float = 65.0
    min_depth_m:   float = 0.0
    max_depth_m:   float = 500.0
    quality_filter: bool = True

    # Results (produced by processing)
    # Processed soundings now live ON DISK (the analysis "project"), not in RAM.
    proc_path:    str = ""                    # path to <name>.proc.h5
    proc_n_points: int = 0
    proc_bbox:    Optional[tuple] = None      # (lat_min, lat_max, lon_min, lon_max)
    depth_datum:  str = "sotto trasd."        # vertical frame of the soundings depth

    grid_depth:  Optional[np.ndarray] = None  # 2D, NaN where no data
    grid_lat:    Optional[np.ndarray] = None  # 2D
    grid_lon:    Optional[np.ndarray] = None  # 2D
    grid_resolution_m: float = 0.1

    def has_file(self) -> bool:
        return bool(self.file_path) and os.path.isfile(self.file_path)

    def has_raw_data(self) -> bool:
        return self.nav_timestamps is not None and self.ping_timestamps is not None

    def has_point_cloud(self) -> bool:
        return bool(self.proc_path) and os.path.isfile(self.proc_path)

    def has_grid(self) -> bool:
        return self.grid_depth is not None


# ── Signal bus: tabs communicate through this instead of direct references ──

class SuiteSignals(QObject):
    file_loaded    = Signal(str)    # file path loaded successfully
    data_loaded    = Signal()       # HDF5 nav+bathy arrays loaded
    config_changed = Signal()       # lever arm / filters changed
    pc_ready       = Signal()       # point cloud computed
    grid_ready     = Signal()       # grid computed
    status_msg     = Signal(str)    # short status bar message


# ── Main window ───────────────────────────────────────────────────────────────

class ProcessingSuiteWindow(QMainWindow):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Processing Suite")
        self.resize(1400, 900)

        self._state   = ProcessingState()
        self._signals = SuiteSignals(self)

        self._build_ui()
        self._connect_signals()

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        # ── Top toolbar ──
        tb = QToolBar("File")
        tb.setMovable(False)
        tb.setFloatable(False)
        tb.setStyleSheet("QToolBar { spacing: 6px; padding: 4px; }")
        self.addToolBar(Qt.TopToolBarArea, tb)

        self._btn_open_h5 = QPushButton("📂 Apri HDF5")
        self._btn_open_h5.setToolTip("Apri file missione HDF5 (sostituisce il set corrente)")
        self._btn_open_h5.clicked.connect(lambda: self._pick_file("hdf5"))
        tb.addWidget(self._btn_open_h5)

        self._btn_add_h5 = QPushButton("➕ Aggiungi HDF5")
        self._btn_add_h5.setToolTip(
            "Aggiungi altri file HDF5 (anche da cartelle/giornate diverse) al set corrente.\n"
            "Le parti vengono ordinate per tempo di acquisizione."
        )
        self._btn_add_h5.clicked.connect(self._pick_add_hdf5)
        tb.addWidget(self._btn_add_h5)

        self._btn_open_raw = QPushButton("📂 Apri RAW")
        self._btn_open_raw.setToolTip("Apri file .raw (processing completo via analyzer)")
        self._btn_open_raw.clicked.connect(lambda: self._pick_file("raw"))
        tb.addWidget(self._btn_open_raw)

        self._btn_open_proj = QPushButton("📂 Apri progetto")
        self._btn_open_proj.setToolTip(
            "Riapri un progetto già analizzato (.proc.h5): carica direttamente la\n"
            "point cloud, senza rifare la georeferenziazione."
        )
        self._btn_open_proj.clicked.connect(self._pick_project)
        tb.addWidget(self._btn_open_proj)

        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setFrameShadow(QFrame.Sunken)
        tb.addWidget(sep)

        self._lbl_file = QLabel("Nessun file aperto")
        self._lbl_file.setStyleSheet("color: #888; font-size: 11px; margin-left: 6px;")
        tb.addWidget(self._lbl_file)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)

        # ── Tab widget (central) ──
        self._tabs = QTabWidget()
        self._tabs.setDocumentMode(False)
        self._tabs.setTabPosition(QTabWidget.North)
        self.setCentralWidget(self._tabs)

        self._tab_mission    = TabMission(self._state, self._signals)
        self._tab_config     = TabConfig(self._state, self._signals)
        self._tab_pointcloud = TabPointCloud(self._state, self._signals)
        self._tab_grid       = TabGrid(self._state, self._signals)
        self._tab_export     = TabExport(self._state, self._signals)

        self._tabs.addTab(self._tab_mission,    "1 · Missione")
        self._tabs.addTab(self._tab_config,     "2 · Configurazione")
        self._tabs.addTab(self._tab_pointcloud, "3 · Point Cloud")
        self._tabs.addTab(self._tab_grid,       "4 · Griglia")
        self._tabs.addTab(self._tab_export,     "5 · Export")

        # Tabs 2-5 disabled until a file is loaded
        for i in range(1, 5):
            self._tabs.setTabEnabled(i, False)

        # ── Status bar ──
        self._status = QStatusBar()
        self._status.setStyleSheet("font-size: 11px;")
        self.setStatusBar(self._status)
        self._status.showMessage("Apri un file HDF5 o RAW per iniziare.")

    def _connect_signals(self):
        bus = self._signals
        bus.status_msg.connect(self._status.showMessage)
        bus.file_loaded.connect(self._on_file_loaded)
        bus.data_loaded.connect(self._on_data_loaded)
        bus.pc_ready.connect(self._on_pc_ready)
        bus.grid_ready.connect(self._on_grid_ready)

    # ── Slots ─────────────────────────────────────────────────────────────────

    def _pick_file(self, kind: str):
        if kind == "hdf5":
            paths, _ = QFileDialog.getOpenFileNames(
                self, "Apri file missione HDF5 (puoi selezionare più parti)", "",
                "HDF5 (*.h5 *.hdf5);;Tutti i file (*)"
            )
            if paths:
                self.open_files(paths)
        else:
            path, _ = QFileDialog.getOpenFileName(
                self, "Apri file missione RAW", "",
                "RAW (*.raw);;Tutti i file (*)"
            )
            if path:
                self.open_file(path)

    def open_file(self, path: str):
        """Public API — single file (also called by app.py when --file is passed)."""
        self.open_files([path])

    def open_files(self, paths):
        """Open one or more mission files as a NEW set (replaces the current one).
        Multiple HDF5 parts become a single mission, ordered by their actual
        acquisition start time so parts from different folders/days line up correctly
        (the georeferencer needs monotonically increasing nav timestamps)."""
        ext = os.path.splitext(paths[0])[1].lower()
        kind = "hdf5" if ext in (".h5", ".hdf5") else "raw"
        if kind == "hdf5":
            paths = self._sort_hdf5_by_start_time(list(dict.fromkeys(paths)))
        else:
            paths = sorted(paths)
        self._state.file_paths = paths
        self._state.file_path  = paths[0]
        self._state.file_type  = kind
        self._signals.file_loaded.emit(paths[0])

    def _pick_add_hdf5(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Aggiungi file HDF5 (anche da altre cartelle/giornate)", "",
            "HDF5 (*.h5 *.hdf5);;Tutti i file (*)"
        )
        if paths:
            self.add_files(paths)

    def add_files(self, paths):
        """Append HDF5 files to the current set (across folders/days), de-duplicate,
        re-sort by acquisition start time, and refresh the preview."""
        new = [p for p in paths if os.path.splitext(p)[1].lower() in (".h5", ".hdf5")]
        if not new:
            return
        existing = list(self._state.file_paths) if self._state.file_type == "hdf5" else []
        combined = list(dict.fromkeys(existing + new))        # dedupe, preserve order
        combined = self._sort_hdf5_by_start_time(combined)
        self._state.file_paths = combined
        self._state.file_path  = combined[0]
        self._state.file_type  = "hdf5"
        self._signals.file_loaded.emit(combined[0])

    def _pick_project(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Apri progetto analizzato", "",
            "Progetto soundings (*.proc.h5);;HDF5 (*.h5);;Tutti i file (*)"
        )
        if path:
            self.open_project(path)

    def open_project(self, path: str):
        """Reopen an already-analyzed project (.proc.h5): load soundings metadata and
        the stored trajectory straight into the state, then unlock the 3D views —
        no re-georeferencing. The source HDF5 are NOT required."""
        from .processed_store import ProcessedReader
        st = self._state
        try:
            r = ProcessedReader(path)
        except Exception as e:
            self._status.showMessage(f"Impossibile aprire il progetto: {e}")
            return
        try:
            # Reset any raw-mission data — this is a project-only session.
            st.nav_timestamps = st.nav_heading = st.nav_roll = st.nav_pitch = None
            st.ping_timestamps = st.beam_angles_rad = st.beam_slant_m = None
            st.beam_quality = st.n_points_per_ping = st.sound_speed_mps = None
            st.nav_lat = st.nav_lon = st.nav_altitude = st.nav_depth = None

            st.file_type   = "project"
            st.file_path   = path
            st.file_paths  = [path]
            st.proc_path   = path
            st.proc_n_points = r.n_points
            st.proc_bbox   = (r.lat_min, r.lat_max, r.lon_min, r.lon_max)
            st.depth_datum = r.datum

            # Restore processing parameters (for display in the Config tab).
            cfg = r.config or {}
            for k in ("lever_x_m", "lever_y_m", "lever_z_m", "stab_flag",
                      "max_angle_deg", "min_depth_m", "max_depth_m", "quality_filter"):
                if k in cfg:
                    setattr(st, k, cfg[k])

            # Restore the trajectory so the 3D views can draw the track.
            traj = r.read_trajectory()
            if traj:
                st.nav_lat      = traj.get("lat")
                st.nav_lon      = traj.get("lon")
                st.nav_altitude = traj.get("altitude")
                st.nav_depth    = traj.get("depth")
                st.nav_timestamps = traj.get("timestamps")
        finally:
            r.close()

        name = os.path.basename(path)
        self._lbl_file.setText(f"PROGETTO  ·  {name}")
        self._lbl_file.setStyleSheet("color: #ccc; font-size: 11px; margin-left: 6px;")
        self._signals.pc_ready.emit()
        self._status.showMessage(
            f"Progetto aperto: {name}  —  {st.proc_n_points:,} soundings (datum {st.depth_datum}).")

    @staticmethod
    def _sort_hdf5_by_start_time(paths):
        """Order HDF5 parts by their first /navigation/timestamps value (acquisition
        start). Parts whose timestamp cannot be read fall back to filename order and
        go last. Monotonic time order is required by the georeferencer's interpolation."""
        try:
            import h5py
        except Exception:
            return sorted(paths)

        def _t0(p):
            try:
                with h5py.File(p, "r") as f:
                    ts = f["/navigation/timestamps"]
                    if ts.shape[0] > 0:
                        return float(ts[0])
            except Exception:
                pass
            return float("inf")   # unreadable → go last

        return sorted(paths, key=lambda p: (_t0(p), p))

    def _on_file_loaded(self, path: str):
        n = len(self._state.file_paths)
        if n > 1:
            name = f"{os.path.basename(path)}  (+{n - 1} parti)"
        else:
            name = os.path.basename(path)
        kind = self._state.file_type.upper()
        self._lbl_file.setText(f"{kind}  ·  {name}")
        self._lbl_file.setStyleSheet("color: #ccc; font-size: 11px; margin-left: 6px;")
        # Enable config tab immediately; others unlock after data is loaded
        self._tabs.setTabEnabled(1, True)
        self._tabs.setCurrentIndex(0)
        self._status.showMessage(f"File aperto: {name}")

    def _on_data_loaded(self):
        # Unlock tabs that need raw data
        for i in range(1, 4):
            self._tabs.setTabEnabled(i, True)
        self._status.showMessage("Dati caricati — configura le correzioni nel Tab 2, poi processa.")

    def _on_pc_ready(self):
        self._tabs.setTabEnabled(1, True)   # Config (shows the params used)
        self._tabs.setTabEnabled(2, True)   # Point cloud
        self._tabs.setTabEnabled(3, True)   # Grid
        self._tabs.setTabEnabled(4, True)   # Export (at least XYZ)
        self._tabs.setCurrentIndex(2)       # Jump to point cloud
        n = self._state.proc_n_points
        self._status.showMessage(f"Progetto pronto — {n:,} soundings su disco.")

    def _on_grid_ready(self):
        self._tabs.setTabEnabled(4, True)
        self._tabs.setCurrentIndex(3)
        rows, cols = self._state.grid_depth.shape
        self._status.showMessage(f"Griglia pronta — {cols}×{rows} celle @ {self._state.grid_resolution_m:.2f} m.")

    def closeEvent(self, event):
        # Let each tab clean up OpenGL resources before the window closes
        for tab in (self._tab_pointcloud, self._tab_grid):
            if hasattr(tab, "cleanup"):
                tab.cleanup()
        super().closeEvent(event)
