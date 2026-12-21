"""
tab_pointcloud.py  —  Tab 3: georeferenced point cloud viewer.

Uses PyQtGraph GLViewWidget (OpenGL) for fluid rendering of millions of points.
Shows:
  - Beam scatter: each valid beam as a coloured point (colour = depth)
  - Drone trajectory: line from nav lat/lon (toggle on/off)

Controls:
  - Colormap selector
  - Depth range (auto / manual)
  - Point size
  - Trajectory toggle
"""

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QGroupBox, QFormLayout, QLabel, QComboBox,
    QDoubleSpinBox, QCheckBox, QPushButton,
    QSizePolicy, QSlider,
)

try:
    import pyqtgraph as pg
    import pyqtgraph.opengl as gl
    _HAS_GL = True
except ImportError:
    _HAS_GL = False

from ._colorbar import DepthColorbar
from ._scalebar import ScaleBarOverlay

try:
    import matplotlib as _mpl
    import matplotlib.cm as _cm
    _HAS_MPL = True
except ImportError:
    _HAS_MPL = False

_COLORMAPS = [
    ("Jet (arcobaleno)",  "jet_r"),
    ("Viridis",           "viridis_r"),
    ("Plasma",            "plasma_r"),
    ("Turbo",             "turbo_r"),
    ("Blu-Giallo",        "cool"),
    ("Grigio",            "gray_r"),
]


def _depth_to_rgba(depth: np.ndarray, vmin: float, vmax: float, cmap_name: str) -> np.ndarray:
    """Return (N, 4) float32 RGBA array in [0,1] for GLScatterPlotItem."""
    if not _HAS_MPL:
        # Fallback: blue → red
        t = np.clip((depth - vmin) / max(vmax - vmin, 1e-6), 0, 1).astype(np.float32)
        rgba = np.column_stack([t, np.zeros_like(t), 1.0 - t,
                                np.full(t.shape, 0.85, dtype=np.float32)])
        return rgba

    if hasattr(_mpl, "colormaps"):
        cmap = _mpl.colormaps[cmap_name]
    else:
        cmap = _cm.get_cmap(cmap_name)

    t = np.clip((depth - vmin) / max(vmax - vmin, 1e-6), 0, 1)
    rgba = cmap(t).astype(np.float32)   # (N, 4) RGBA in [0,1]
    rgba[:, 3] = 0.5
    return rgba


class TabPointCloud(QWidget):

    def __init__(self, state, signals, parent=None):
        super().__init__(parent)
        self._state       = state
        self._signals     = signals
        self._scatter     = None
        self._traj        = None
        self._display_idx = None   # (unused; kept for compatibility)
        self._disp_depth  = None   # decimated depths currently shown (for recolor)
        self._origin_lat  = 0.0
        self._origin_lon  = 0.0
        self._build_ui()
        signals.pc_ready.connect(self._on_pc_ready)

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Horizontal)
        root.addWidget(splitter)

        # ── Left controls ──
        ctrl = QWidget()
        ctrl.setFixedWidth(240)
        cv = QVBoxLayout(ctrl)
        cv.setContentsMargins(10, 12, 10, 12)
        cv.setSpacing(10)
        splitter.addWidget(ctrl)

        # Colormap
        grp_vis = QGroupBox("Visualizzazione")
        fv = QFormLayout(grp_vis)
        fv.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)

        self._cmap_combo = QComboBox()
        self._cmap_combo.setFixedWidth(170)
        for label, name in _COLORMAPS:
            self._cmap_combo.addItem(label, userData=name)
        fv.addRow("Colormap:", self._cmap_combo)

        self._chk_auto_range = QCheckBox("Auto range (min/max)")
        self._chk_auto_range.setChecked(True)
        self._chk_auto_range.toggled.connect(self._on_auto_toggled)
        fv.addRow(self._chk_auto_range)

        def _dspin(lo, hi, val):
            s = QDoubleSpinBox()
            s.setRange(lo, hi)
            s.setDecimals(1)
            s.setSingleStep(0.5)
            s.setSuffix(" m")
            s.setValue(val)
            s.setFixedWidth(90)
            s.setEnabled(False)
            return s

        self._spin_vmin = _dspin(0, 500, 0.0)
        self._spin_vmax = _dspin(0, 500, 50.0)
        fv.addRow("Min (sup.):", self._spin_vmin)
        fv.addRow("Max (fond.):", self._spin_vmax)

        self._btn_apply_color = QPushButton("Applica colori")
        self._btn_apply_color.setMinimumHeight(30)
        self._btn_apply_color.setEnabled(False)
        self._btn_apply_color.clicked.connect(self._recolor)
        fv.addRow(self._btn_apply_color)

        # Point size
        self._size_slider = QSlider(Qt.Horizontal)
        self._size_slider.setRange(1, 8)
        self._size_slider.setValue(2)
        self._size_lbl = QLabel("2 px")
        self._size_slider.valueChanged.connect(self._on_size_changed)
        row_sz = QHBoxLayout()
        row_sz.addWidget(self._size_slider)
        row_sz.addWidget(self._size_lbl)
        fv.addRow("Punti:", row_sz)

        # Depth colour legend (colour → metres)
        self._colorbar = DepthColorbar()
        fv.addRow(self._colorbar)

        cv.addWidget(grp_vis)

        # Trajectory
        grp_traj = QGroupBox("Traiettoria")
        ft = QFormLayout(grp_traj)
        self._chk_traj = QCheckBox("Mostra traiettoria drone")
        self._chk_traj.setChecked(True)
        self._chk_traj.toggled.connect(self._on_traj_toggled)
        ft.addRow(self._chk_traj)
        cv.addWidget(grp_traj)

        # Camera
        grp_cam = QGroupBox("Camera")
        fc = QVBoxLayout(grp_cam)
        self._btn_reset_cam = QPushButton("⌖  Reset vista")
        self._btn_reset_cam.clicked.connect(self._reset_camera)
        fc.addWidget(self._btn_reset_cam)

        self._btn_top_view = QPushButton("↑  Vista dall'alto")
        self._btn_top_view.clicked.connect(self._top_view)
        fc.addWidget(self._btn_top_view)
        cv.addWidget(grp_cam)

        # Stats
        self._lbl_stats = QLabel("")
        self._lbl_stats.setStyleSheet("font-size: 10px; color: #888;")
        self._lbl_stats.setWordWrap(True)
        cv.addWidget(self._lbl_stats)

        cv.addStretch()

        # ── Right: 3D viewport ──
        if _HAS_GL:
            self._view = gl.GLViewWidget()
            self._view.setBackgroundColor("#1a1a2e")
            self._view.opts["distance"] = 500
            # Floor reference grid — 10 m squares (horizontal scale)
            self._grid = gl.GLGridItem()
            self._grid.setSize(400, 400)
            self._grid.setSpacing(10, 10)
            self._view.addItem(self._grid)
            self._scalebar = ScaleBarOverlay(self._view)   # dynamic zoom scale
            splitter.addWidget(self._view)
        else:
            lbl = QLabel(
                "PyQtGraph OpenGL non disponibile.\n\n"
                "pip install pyqtgraph PyOpenGL PyOpenGL_accelerate"
            )
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet("font-size: 13px; color: #888;")
            splitter.addWidget(lbl)

        splitter.setSizes([240, 1160])

    # ── Slots ─────────────────────────────────────────────────────────────────

    def _on_pc_ready(self):
        self._refresh()

    def _refresh(self):
        if not _HAS_GL:
            return
        st = self._state
        if not st.has_point_cloud():
            return

        # Read a decimated subset from the on-disk project — the full cloud
        # (hundreds of millions of soundings) never enters RAM.
        MAX_DISPLAY = 3_000_000
        from ..processed_store import ProcessedReader
        try:
            reader = ProcessedReader(st.proc_path)
        except Exception as e:
            self._lbl_stats.setText(f"Errore apertura progetto: {e}")
            return
        try:
            n_total = reader.n_points
            lat, lon, depth = reader.read_decimated(MAX_DISPLAY)
        finally:
            reader.close()

        ok = np.isfinite(depth) & (depth > 0) & np.isfinite(lat) & np.isfinite(lon)
        lat = lat[ok].astype(np.float64)
        lon = lon[ok].astype(np.float64)
        depth = depth[ok].astype(np.float64)
        if depth.size < 1:
            self._lbl_stats.setText("Nessun punto valido nel progetto.")
            return
        # Cache the displayed depths so _recolor doesn't re-read the file.
        self._disp_depth = depth
        self._display_idx = None

        # Local metric coordinates centred on data centroid
        self._origin_lat = float(np.median(lat))
        self._origin_lon = float(np.median(lon))
        M_LAT = 111320.0
        M_LON = 111320.0 * np.cos(np.radians(self._origin_lat))

        x =  (lon - self._origin_lon) * M_LON   # east
        y =  (lat - self._origin_lat) * M_LAT   # north
        z = -depth                               # up positive for GL

        pts = np.column_stack([x, y, z]).astype(np.float32)

        # Colour by depth
        vmin = float(depth.min()) if self._chk_auto_range.isChecked() else self._spin_vmin.value()
        vmax = float(depth.max()) if self._chk_auto_range.isChecked() else self._spin_vmax.value()
        if self._chk_auto_range.isChecked():
            self._spin_vmin.blockSignals(True)
            self._spin_vmax.blockSignals(True)
            self._spin_vmin.setValue(round(vmin, 1))
            self._spin_vmax.setValue(round(vmax, 1))
            self._spin_vmin.blockSignals(False)
            self._spin_vmax.blockSignals(False)

        self._colorbar.set_range(vmin, vmax, self._cmap_combo.currentData(),
                                 getattr(self._state, "depth_datum", "MSL"))

        rgba = _depth_to_rgba(depth, vmin, vmax, self._cmap_combo.currentData())

        # Remove old scatter
        if self._scatter is not None:
            self._view.removeItem(self._scatter)

        size = self._size_slider.value()
        self._scatter = gl.GLScatterPlotItem(pos=pts, color=rgba,
                                             size=size, pxMode=True)
        self._view.addItem(self._scatter)

        # Trajectory
        self._rebuild_trajectory()

        # Enable color controls now that data is loaded
        self._btn_apply_color.setEnabled(True)

        # Reposition grid at sea floor level
        z_floor = float(np.nanmean(-depth)) - 5.0
        self._grid.resetTransform()
        self._grid.translate(0, 0, z_floor)

        # Auto-fit camera
        self._reset_camera()

        n_disp = depth.size
        disp_note = f" (display: {n_disp:,})" if n_disp < n_total else ""
        self._lbl_stats.setText(
            f"{n_total:,} punti{disp_note}\n"
            f"Depth: {vmin:.1f} – {vmax:.1f} m\n"
            f"Area: ~{(x.max()-x.min()):.0f} × {(y.max()-y.min()):.0f} m"
        )

    def _rebuild_trajectory(self):
        if not _HAS_GL:
            return
        if self._traj is not None:
            self._view.removeItem(self._traj)
            self._traj = None

        if not self._chk_traj.isChecked():
            return

        st = self._state
        if st.nav_lat is None or st.nav_lon is None:
            return

        valid = np.isfinite(st.nav_lat) & np.isfinite(st.nav_lon) & (st.nav_lat != 0.0)
        if not np.any(valid):
            return

        M_LAT = 111320.0
        M_LON = 111320.0 * np.cos(np.radians(self._origin_lat))
        x = (st.nav_lon[valid] - self._origin_lon) * M_LON
        y = (st.nav_lat[valid] - self._origin_lat) * M_LAT

        # Z = drone vertical position. Prefer INS altitude (positive up); fall back
        # to -depth (pressure sensor, positive down) only if altitude is absent.
        if st.nav_altitude is not None and np.any(np.isfinite(st.nav_altitude)):
            alt = st.nav_altitude[valid]
            z = np.where(np.isfinite(alt), alt, 0.0)
        elif st.nav_depth is not None:
            dep = st.nav_depth[valid]
            z = -np.where(np.isfinite(dep), dep, 0.0)
        else:
            z = np.zeros(x.shape[0])

        # Downsample to 5000 points max for line rendering
        n = x.shape[0]
        if n > 5000:
            idx = np.linspace(0, n - 1, 5000, dtype=int)
            x, y, z = x[idx], y[idx], z[idx]

        pts  = np.column_stack([x, y, z]).astype(np.float32)
        color = (1.0, 0.6, 0.0, 0.9)   # orange
        self._traj = gl.GLLinePlotItem(pos=pts, color=color, width=2.0, antialias=False)
        self._view.addItem(self._traj)

    def _recolor(self):
        if not _HAS_GL or self._scatter is None:
            return
        depth = getattr(self, "_disp_depth", None)
        if depth is None:
            return
        vmin  = self._spin_vmin.value() if not self._chk_auto_range.isChecked() else float(depth.min())
        vmax  = self._spin_vmax.value() if not self._chk_auto_range.isChecked() else float(depth.max())
        self._colorbar.set_range(vmin, vmax, self._cmap_combo.currentData(),
                                 getattr(self._state, "depth_datum", "MSL"))
        rgba  = _depth_to_rgba(depth, vmin, vmax, self._cmap_combo.currentData())
        self._scatter.setData(color=rgba)

    def _on_auto_toggled(self, checked: bool):
        self._spin_vmin.setEnabled(not checked)
        self._spin_vmax.setEnabled(not checked)

    def _on_size_changed(self, val: int):
        self._size_lbl.setText(f"{val} px")
        if self._scatter is not None:
            self._scatter.setData(size=val)

    def _on_traj_toggled(self, checked: bool):
        self._rebuild_trajectory()

    def _reset_camera(self):
        if not _HAS_GL:
            return
        st = self._state
        if not st.has_point_cloud() or not st.proc_bbox:
            return
        lat_min, lat_max, lon_min, lon_max = st.proc_bbox
        M_LAT = 111320.0
        M_LON = 111320.0 * np.cos(np.radians(self._origin_lat))
        x_range = (lon_max - lon_min) * M_LON
        y_range = (lat_max - lat_min) * M_LAT
        dist = max(x_range, y_range) * 1.5
        self._view.opts["distance"] = dist
        self._view.opts["elevation"] = 30
        self._view.opts["azimuth"] = 45
        self._view.update()

    def _top_view(self):
        if not _HAS_GL:
            return
        self._view.opts["elevation"] = 89
        self._view.opts["azimuth"] = 0
        self._view.update()

    def cleanup(self):
        if _HAS_GL and hasattr(self, "_view"):
            self._view.clear()
