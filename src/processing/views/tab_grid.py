"""
tab_grid.py  —  Tab 4: gridded bathymetric surface viewer.

Takes the point cloud from ProcessingState, bins it into a regular grid,
and renders it as a coloured mesh using PyQtGraph GLMeshItem.

Controls:
  - Grid resolution (m)
  - Colormap + depth range
  - Vertical exaggeration
  - Trajectory toggle (same as point cloud tab)
"""

import os
import numpy as np
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QGroupBox, QFormLayout, QLabel, QComboBox,
    QDoubleSpinBox, QCheckBox, QPushButton, QSlider,
    QProgressBar,
)

try:
    import pyqtgraph.opengl as gl
    import pyqtgraph as pg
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
    ("Blues",             "Blues"),
    ("Grigio",            "gray_r"),
]


# ── Gridding worker ───────────────────────────────────────────────────────────

class _GridWorker(QThread):
    progress = Signal(str)
    done     = Signal(object)   # dict with grid arrays
    error    = Signal(str)

    def __init__(self, state, resolution_m: float, method: str = "mean",
                 fill_gaps: bool = False, outlier_k: float = 0.0,
                 angle_weight: bool = False, weight_power: float = 2.0):
        super().__init__()
        self._st        = state
        self._res       = resolution_m
        self._method    = method       # mean | median | min | max
        self._fill      = fill_gaps     # optional: interpolate empty cells
        self._outlier_k = outlier_k     # 0 = off; else reject beyond k·MAD
        self._angle_w   = angle_weight  # weight soundings by beam angle (mean only)
        self._weight_p  = weight_power  # w = cos(theta) ** power

    def run(self):
        st  = self._st
        res = self._res
        try:
            from ..processed_store import ProcessedReader
            if not (st.proc_path and os.path.isfile(st.proc_path)):
                self.error.emit("Nessun progetto analizzato.\n"
                                "Esegui prima «Processa → progetto» nel tab Config.")
                return
            reader = ProcessedReader(st.proc_path)
            try:
                self._run_grid(reader)
            finally:
                reader.close()
        except Exception as e:
            import traceback
            self.error.emit(f"{e}\n{traceback.format_exc()}")

    def _run_grid(self, reader):
        res = self._res
        n_total = reader.n_points
        if n_total < 3:
            self.error.emit("Punti validi insufficienti per la griglia.")
            return

        # Grid geometry from the project bounding box (no full scan needed).
        lat_min, lat_max = reader.lat_min, reader.lat_max
        lon_min, lon_max = reader.lon_min, reader.lon_max
        mean_lat = 0.5 * (lat_min + lat_max)
        M_LAT = 111320.0
        M_LON = 111320.0 * np.cos(np.radians(mean_lat))
        dlat  = res / M_LAT
        dlon  = res / M_LON
        n_rows = max(2, int(np.ceil((lat_max - lat_min) / dlat)) + 1)
        n_cols = max(2, int(np.ceil((lon_max - lon_min) / dlon)) + 1)
        lats_1d = lat_min + np.arange(n_rows) * dlat
        lons_1d = lon_min + np.arange(n_cols) * dlon

        # ── Depth distribution + MAD outlier limit, from a decimated sample
        # (reading every sounding just for percentiles would be wasteful).
        self.progress.emit("Campionamento distribuzione profondità…")
        s_lat, s_lon, s_dep = reader.read_decimated(2_000_000)
        sok = np.isfinite(s_dep) & (s_dep > 0)
        s_dep = s_dep[sok]
        if s_dep.size < 3:
            self.error.emit("Punti validi insufficienti per la griglia.")
            return
        pct = [float(x) for x in np.percentile(s_dep, [0, 1, 50, 99, 100])]
        out_lim = None
        if self._outlier_k and self._outlier_k > 0:
            med = float(np.median(s_dep))
            mad = float(np.median(np.abs(s_dep - med)))
            if mad > 0:
                out_lim = (med, self._outlier_k * 1.4826 * mad)  # (centre, half-width)
        del s_lat, s_lon, s_dep

        method = self._method if self._method in ("mean", "median", "min", "max") else "mean"
        if method == "median":
            depth_grid, n_out = self._grid_median(
                reader, lons_1d, lats_1d, dlon, dlat, out_lim, n_total)
        else:
            depth_grid, n_out = self._grid_streaming(
                reader, method, lons_1d, lats_1d, dlon, dlat, out_lim, n_total)
        weighted_used = (method == "mean" and self._angle_w and reader.has_angle)

        n_before = int(np.isfinite(depth_grid).sum())
        if self._fill:
            self.progress.emit("Riempimento buchi (interpolazione)…")
            depth_grid = self._fill_gaps(depth_grid)
        n_after = int(np.isfinite(depth_grid).sum())

        lon_g, lat_g = np.meshgrid(lons_1d, lats_1d)

        self.progress.emit("Completato.")
        self.done.emit({
            "depth_grid": depth_grid.astype(np.float32),
            "lat_grid":   lat_g.astype(np.float32),
            "lon_grid":   lon_g.astype(np.float32),
            "lat_min": lat_min, "lat_max": lat_max,
            "lon_min": lon_min, "lon_max": lon_max,
            "resolution_m": res,
            "mean_lat": mean_lat,
            "method": method,
            "filled": self._fill,
            "n_filled": max(0, n_after - n_before),
            "pct": pct,              # [p0, p1, p50, p99, p100] from decimated sample
            "n_outliers": n_out,     # soundings rejected by the MAD filter
            "angle_weighted": weighted_used,
            "weight_power": self._weight_p,
        })

    def _cell_index(self, lon, lat, lons_1d, lats_1d, dlon, dlat):
        n_rows = lats_1d.size; n_cols = lons_1d.size
        ix = np.clip(np.floor((lon - lons_1d[0]) / dlon + 0.5).astype(np.int64), 0, n_cols - 1)
        iy = np.clip(np.floor((lat - lats_1d[0]) / dlat + 0.5).astype(np.int64), 0, n_rows - 1)
        return iy, ix

    def _grid_streaming(self, reader, method, lons_1d, lats_1d, dlon, dlat, out_lim, n_total):
        """mean/min/max in a single streaming pass — bounded RAM (one grid).

        For the mean, optional beam-angle weighting (down-weights outer beams):
        each sounding contributes with w = cos(theta)**power, so near-nadir beams
        (low uncertainty) dominate the cell estimate and grazing-angle beams (noisy)
        are suppressed — the single biggest lever on surface smoothness after
        outlier rejection."""
        n_rows = lats_1d.size; n_cols = lons_1d.size
        weighted = (method == "mean" and self._angle_w and reader.has_angle)
        power = float(self._weight_p)
        if method in ("min", "max"):
            acc = np.full((n_rows, n_cols),
                          np.inf if method == "min" else -np.inf, dtype=np.float64)
        else:
            s = np.zeros((n_rows, n_cols), dtype=np.float64)   # Σ (w·d), w=1 if unweighted
        wsum = np.zeros((n_rows, n_cols), dtype=np.float64) if weighted else None
        cnt = np.zeros((n_rows, n_cols), dtype=np.int64)
        n_out = 0
        done = 0
        for block in reader.iter_chunks(with_angle=weighted):
            if weighted:
                lat, lon, dep, ang = block
            else:
                lat, lon, dep = block; ang = None
            m = np.isfinite(dep) & (dep > 0) & np.isfinite(lat) & np.isfinite(lon)
            if out_lim is not None:
                m &= np.abs(dep.astype(np.float64) - out_lim[0]) <= out_lim[1]
                n_out += int(np.sum((np.isfinite(dep) & (dep > 0)) & ~m))
            if np.any(m):
                la = lat[m]; lo = lon[m]; d = dep[m].astype(np.float64)
                iy, ix = self._cell_index(lo, la, lons_1d, lats_1d, dlon, dlat)
                if method == "min":
                    np.minimum.at(acc, (iy, ix), d)
                elif method == "max":
                    np.maximum.at(acc, (iy, ix), d)
                elif weighted:
                    a = ang[m].astype(np.float64)
                    w = np.cos(a) ** power
                    # Soundings with no stored angle fall back to full weight.
                    w = np.where(np.isfinite(w), w, 1.0)
                    np.clip(w, 0.0, None, out=w)
                    np.add.at(s, (iy, ix), w * d)
                    np.add.at(wsum, (iy, ix), w)
                else:
                    np.add.at(s, (iy, ix), d)
                np.add.at(cnt, (iy, ix), 1)
            done += dep.shape[0]
            tag = "media pesata" if weighted else method
            self.progress.emit(f"Griglia ({tag}) {100 * done // max(1, n_total)} %…")
        grid = np.full((n_rows, n_cols), np.nan, dtype=np.float32)
        occ = cnt > 0
        if method in ("min", "max"):
            grid[occ] = acc[occ].astype(np.float32)
        elif weighted:
            good = occ & (wsum > 0)
            grid[good] = (s[good] / wsum[good]).astype(np.float32)
        else:
            grid[occ] = (s[occ] / cnt[occ]).astype(np.float32)
        return grid, n_out

    def _grid_median(self, reader, lons_1d, lats_1d, dlon, dlat, out_lim, n_total):
        """Median needs every per-cell value → process the grid in horizontal
        latitude bands, one streaming pass per band, so RAM stays bounded."""
        try:
            from scipy.stats import binned_statistic_2d
            _has_scipy = True
        except Exception:
            _has_scipy = False
        n_rows = lats_1d.size; n_cols = lons_1d.size
        grid = np.full((n_rows, n_cols), np.nan, dtype=np.float32)
        n_out = 0
        # Band height: aim ~15M soundings per band assuming uniform spatial density.
        pts_per_row = max(1.0, n_total / max(1, n_rows))
        band_rows = max(1, int(15_000_000 / pts_per_row))
        x_edges = np.concatenate([lons_1d - dlon / 2.0, [lons_1d[-1] + dlon / 2.0]])
        n_bands = int(np.ceil(n_rows / band_rows))
        for b in range(n_bands):
            r0 = b * band_rows
            r1 = min(r0 + band_rows, n_rows)
            lat_lo = lats_1d[r0] - dlat / 2.0
            lat_hi = lats_1d[r1 - 1] + dlat / 2.0
            band_lat = []; band_lon = []; band_dep = []
            for lat, lon, dep in reader.iter_chunks():
                m = (np.isfinite(dep) & (dep > 0) & np.isfinite(lat) & np.isfinite(lon)
                     & (lat >= lat_lo) & (lat < lat_hi))
                if out_lim is not None:
                    m &= np.abs(dep.astype(np.float64) - out_lim[0]) <= out_lim[1]
                if np.any(m):
                    band_lat.append(lat[m]); band_lon.append(lon[m])
                    band_dep.append(dep[m].astype(np.float64))
            self.progress.emit(f"Griglia (median) banda {b+1}/{n_bands}…")
            if not band_lat:
                continue
            la = np.concatenate(band_lat); lo = np.concatenate(band_lon)
            d  = np.concatenate(band_dep)
            y_edges = np.concatenate([lats_1d[r0:r1] - dlat / 2.0,
                                      [lats_1d[r1 - 1] + dlat / 2.0]])
            if _has_scipy:
                sub, _, _, _ = binned_statistic_2d(
                    lo, la, d, statistic="median", bins=[x_edges, y_edges])
                grid[r0:r1, :] = sub.T.astype(np.float32)
            else:
                # Fallback: mean within band
                s = np.zeros((r1 - r0, n_cols)); c = np.zeros((r1 - r0, n_cols), dtype=np.int64)
                iy, ix = self._cell_index(lo, la, lons_1d, lats_1d, dlon, dlat)
                iy = iy - r0
                np.add.at(s, (iy, ix), d); np.add.at(c, (iy, ix), 1)
                occ = c > 0
                sub = np.full((r1 - r0, n_cols), np.nan, dtype=np.float32)
                sub[occ] = (s[occ] / c[occ]).astype(np.float32)
                grid[r0:r1, :] = sub
        return grid, n_out

    def _fill_gaps(self, grid):
        """Linear interpolation of empty cells INSIDE the data hull; outside stays NaN."""
        try:
            from scipy.interpolate import griddata
        except Exception:
            return grid
        valid = np.isfinite(grid)
        if valid.sum() < 3 or valid.all():
            return grid
        rr, cc = np.nonzero(valid)
        qr, qc = np.nonzero(~valid)
        filled = griddata(np.column_stack([rr, cc]), grid[valid],
                          np.column_stack([qr, qc]), method="linear")
        out = grid.copy()
        out[qr, qc] = filled   # NaN remains outside the convex hull
        return out


def _make_mesh_arrays(depth_grid, lat_grid, lon_grid, mean_lat, vex):
    """Convert 2D grids to GL-ready vertices + faces + per-vertex colours."""
    n_rows, n_cols = depth_grid.shape
    M_LAT = 111320.0
    M_LON = 111320.0 * np.cos(np.radians(mean_lat))
    origin_lat = float(np.nanmean(lat_grid))
    origin_lon = float(np.nanmean(lon_grid))

    x = ((lon_grid - origin_lon) * M_LON).ravel().astype(np.float32)
    y = ((lat_grid - origin_lat) * M_LAT).ravel().astype(np.float32)
    dep = depth_grid.ravel()
    z   = np.where(np.isfinite(dep), -dep * vex, 0.0).astype(np.float32)

    verts = np.column_stack([x, y, z])

    # Build face index grid (two triangles per quad)
    r  = np.arange(n_rows - 1)
    c  = np.arange(n_cols - 1)
    rr, cc = np.meshgrid(r, c, indexing="ij")
    i00 = (rr     * n_cols + cc    ).ravel()
    i01 = (rr     * n_cols + cc + 1).ravel()
    i10 = ((rr+1) * n_cols + cc    ).ravel()
    i11 = ((rr+1) * n_cols + cc + 1).ravel()
    faces = np.column_stack([
        np.vstack([i00, i01, i10]),
        np.vstack([i01, i11, i10]),
    ]).T.reshape(-1, 3).astype(np.uint32)

    # Mark faces with any NaN vertex as degenerate (set to face 0 duplicate)
    nan_v = ~np.isfinite(dep)
    bad   = nan_v[faces[:, 0]] | nan_v[faces[:, 1]] | nan_v[faces[:, 2]]
    faces[bad] = 0   # degenerate → invisible

    return verts, faces, origin_lat, origin_lon


def _depth_to_rgba_grid(depth_grid, vmin, vmax, cmap_name):
    dep = depth_grid.ravel()
    rgba = np.zeros((dep.size, 4), dtype=np.float32)
    valid = np.isfinite(dep)
    if not _HAS_MPL:
        t = np.clip((dep[valid] - vmin) / max(vmax - vmin, 1e-6), 0, 1)
        rgba[valid, 0] = t
        rgba[valid, 2] = 1.0 - t
        rgba[valid, 3] = 1.0
    else:
        if hasattr(_mpl, "colormaps"):
            cmap = _mpl.colormaps[cmap_name]
        else:
            cmap = _cm.get_cmap(cmap_name)
        t = np.clip((dep[valid] - vmin) / max(vmax - vmin, 1e-6), 0, 1)
        c = cmap(t).astype(np.float32)
        rgba[valid] = c
    rgba[~valid, 3] = 0.0
    return rgba


def _shading_intensity(depth_grid, res_m, vex):
    """Per-vertex Lambert lighting factor from the surface normals (depth gradient).
    Returns a flat array matching the ravel order of the mesh vertices."""
    z = np.where(np.isfinite(depth_grid), -depth_grid * vex, np.nan)
    gy, gx = np.gradient(z, res_m, res_m)      # d/drow(lat/y), d/dcol(lon/x)
    nx, ny = -gx, -gy
    norm = np.sqrt(nx * nx + ny * ny + 1.0)
    nx /= norm; ny /= norm; nz = 1.0 / norm
    L = np.array([0.4, 0.35, 0.85]); L /= np.linalg.norm(L)
    dot = nx * L[0] + ny * L[1] + nz * L[2]
    inten = 0.45 + 0.55 * np.clip(dot, 0.0, 1.0)
    inten = np.where(np.isfinite(inten), inten, 1.0)   # edges near holes → flat
    return inten.ravel().astype(np.float32)


# ── Tab widget ────────────────────────────────────────────────────────────────

class TabGrid(QWidget):

    def __init__(self, state, signals, parent=None):
        super().__init__(parent)
        self._state   = state
        self._signals = signals
        self._worker  = None
        self._mesh    = None
        self._traj    = None
        self._grid_data = None
        self._origin_lat = 0.0
        self._origin_lon = 0.0
        self._geo      = None
        self._build_ui()
        signals.pc_ready.connect(self._on_pc_ready)
        signals.data_loaded.connect(self._on_data_loaded)

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Horizontal)
        root.addWidget(splitter)

        # ── Left controls ──
        ctrl = QWidget()
        ctrl.setFixedWidth(250)
        cv = QVBoxLayout(ctrl)
        cv.setContentsMargins(10, 12, 10, 12)
        cv.setSpacing(10)
        splitter.addWidget(ctrl)

        # Grid params
        grp_grid = QGroupBox("Griglia")
        fg = QFormLayout(grp_grid)
        fg.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        self._spin_res = QDoubleSpinBox()
        self._spin_res.setRange(0.02, 5.0)
        self._spin_res.setSingleStep(0.05)
        self._spin_res.setDecimals(2)
        self._spin_res.setValue(0.1)
        self._spin_res.setSuffix(" m")
        self._spin_res.setFixedWidth(90)
        fg.addRow("Risoluzione:", self._spin_res)

        # Binning method
        self._method_combo = QComboBox()
        self._method_combo.setFixedWidth(150)
        for label, key in [
            ("Media",            "mean"),
            ("Mediana",          "median"),
            ("Min (bassofondo)", "min"),
            ("Max (profondo)",   "max"),
        ]:
            self._method_combo.addItem(label, userData=key)
        fg.addRow("Metodo:", self._method_combo)

        # Optional gap filling (OFF by default — holes are NOT filled unless asked)
        self._chk_fill = QCheckBox("Riempi buchi (interpola)")
        self._chk_fill.setChecked(False)
        self._chk_fill.setToolTip(
            "Se attivo, interpola le celle vuote INTERNE all'area dei dati.\n"
            "Le zone fuori dall'area coperta restano vuote (NaN)."
        )
        fg.addRow(self._chk_fill)

        # Statistical outlier rejection (robust, MAD-based) on the soundings
        self._chk_outlier = QCheckBox("Filtra outlier")
        self._chk_outlier.setChecked(False)
        self._chk_outlier.setToolTip(
            "Scarta le profondità anomale (rumore) prima del binning, con un criterio\n"
            "robusto mediana ± k·MAD. Abbassa k per filtrare più aggressivamente."
        )
        fg.addRow(self._chk_outlier)
        self._spin_outlier_k = QDoubleSpinBox()
        self._spin_outlier_k.setRange(1.0, 10.0)
        self._spin_outlier_k.setSingleStep(0.5)
        self._spin_outlier_k.setDecimals(1)
        self._spin_outlier_k.setValue(3.0)
        self._spin_outlier_k.setFixedWidth(90)
        fg.addRow("k (× MAD):", self._spin_outlier_k)

        # Beam-angle weighting (mean only): down-weight grazing-angle beams.
        self._chk_angw = QCheckBox("Pesa per angolo di beam")
        self._chk_angw.setChecked(False)
        self._chk_angw.setToolTip(
            "Media pesata: ogni sounding pesa cos(θ)^p (θ = angolo del beam).\n"
            "I beam esterni (rumorosi) pesano meno, quelli al nadir dominano →\n"
            "superficie più liscia, stile CUBE. Solo con metodo «Media»; richiede\n"
            "un progetto elaborato dopo l'aggiunta di questa funzione."
        )
        self._chk_angw.toggled.connect(lambda c: self._spin_angw_p.setEnabled(c))
        fg.addRow(self._chk_angw)
        self._spin_angw_p = QDoubleSpinBox()
        self._spin_angw_p.setRange(0.5, 6.0)
        self._spin_angw_p.setSingleStep(0.5)
        self._spin_angw_p.setDecimals(1)
        self._spin_angw_p.setValue(2.0)
        self._spin_angw_p.setFixedWidth(90)
        self._spin_angw_p.setEnabled(False)
        self._spin_angw_p.setToolTip("Esponente p in cos(θ)^p. Più alto = più "
                                     "aggressivo nel sopprimere i beam esterni.")
        fg.addRow("Esponente p:", self._spin_angw_p)

        self._btn_grid = QPushButton("▶  Calcola griglia")
        self._btn_grid.setEnabled(False)
        self._btn_grid.clicked.connect(self._on_grid)
        fg.addRow(self._btn_grid)
        self._lbl_progress = QLabel("")
        self._lbl_progress.setStyleSheet("font-size: 10px; color: #aaa;")
        fg.addRow(self._lbl_progress)
        cv.addWidget(grp_grid)

        # Visualisation
        grp_vis = QGroupBox("Visualizzazione")
        fv = QFormLayout(grp_vis)
        fv.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        self._cmap_combo = QComboBox()
        self._cmap_combo.setFixedWidth(170)
        for label, name in _COLORMAPS:
            self._cmap_combo.addItem(label, userData=name)
        fv.addRow("Colormap:", self._cmap_combo)

        self._chk_auto = QCheckBox("Auto range")
        self._chk_auto.setChecked(True)
        self._chk_auto.toggled.connect(self._on_auto_toggled)
        fv.addRow(self._chk_auto)

        def _dspin(val):
            s = QDoubleSpinBox()
            s.setRange(0, 500); s.setDecimals(1)
            s.setSingleStep(0.5); s.setSuffix(" m")
            s.setValue(val); s.setFixedWidth(90)
            s.setEnabled(False)
            return s
        self._spin_vmin = _dspin(0)
        self._spin_vmax = _dspin(50)
        fv.addRow("Min:", self._spin_vmin)
        fv.addRow("Max:", self._spin_vmax)

        # Vertical exaggeration
        self._vex_slider = QSlider(Qt.Horizontal)
        self._vex_slider.setRange(1, 30)
        self._vex_slider.setValue(5)
        self._vex_lbl = QLabel("×5")
        self._vex_slider.valueChanged.connect(self._on_vex_changed)
        row_vex = QHBoxLayout()
        row_vex.addWidget(self._vex_slider)
        row_vex.addWidget(self._vex_lbl)
        fv.addRow("V.exag.:", row_vex)

        # Optional surface shading (lighting) to make relief pop
        self._chk_shade = QCheckBox("Ombreggiatura 3D")
        self._chk_shade.setChecked(True)
        self._chk_shade.setToolTip(
            "Illuminazione della superficie (normali dal rilievo) per far risaltare\n"
            "la forma 3D. Si applica con 'Applica visualizzazione'."
        )
        fv.addRow(self._chk_shade)

        # Visualisation changes are applied only on this button (never live)
        self._btn_apply_view = QPushButton("Applica visualizzazione")
        self._btn_apply_view.setMinimumHeight(28)
        self._btn_apply_view.clicked.connect(self._apply_view)
        fv.addRow(self._btn_apply_view)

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
        btn_rc = QPushButton("⌖  Reset vista")
        btn_rc.clicked.connect(self._reset_camera)
        fc.addWidget(btn_rc)
        btn_top = QPushButton("↑  Vista dall'alto")
        btn_top.clicked.connect(self._top_view)
        fc.addWidget(btn_top)
        cv.addWidget(grp_cam)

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
            self._gl_grid = gl.GLGridItem()
            self._gl_grid.setSize(400, 400)
            self._gl_grid.setSpacing(10, 10)   # 10 m reference squares (horizontal scale)
            self._view.addItem(self._gl_grid)
            self._scalebar = ScaleBarOverlay(self._view)   # dynamic zoom scale
            splitter.addWidget(self._view)
        else:
            lbl = QLabel("PyQtGraph OpenGL non disponibile.\npip install pyqtgraph PyOpenGL")
            lbl.setAlignment(Qt.AlignCenter)
            splitter.addWidget(lbl)

        splitter.setSizes([250, 1150])

    # ── Slots ─────────────────────────────────────────────────────────────────

    def _on_data_loaded(self):
        # HDF5 loaded → can grid directly; georeferencing runs automatically if needed.
        self._btn_grid.setEnabled(True)
        self._lbl_progress.setText("HDF5 caricato — premi Calcola griglia.")

    def _on_pc_ready(self):
        self._btn_grid.setEnabled(True)
        self._lbl_progress.setText("Point cloud pronto — premi Calcola griglia.")
        self._sync_angle_weight()

    def _sync_angle_weight(self):
        """Enable the beam-angle weighting control only if the open project stores
        per-sounding angles (projects made before this feature do not)."""
        has_angle = False
        st = self._state
        try:
            if st.proc_path and os.path.isfile(st.proc_path):
                from ..processed_store import ProcessedReader
                r = ProcessedReader(st.proc_path)
                has_angle = bool(getattr(r, "has_angle", False))
                r.close()
        except Exception:
            has_angle = False
        self._chk_angw.setEnabled(has_angle)
        self._spin_angw_p.setEnabled(has_angle and self._chk_angw.isChecked())
        if has_angle:
            self._chk_angw.setText("Pesa per angolo di beam")
        else:
            self._chk_angw.setChecked(False)
            # Make the disabled state self-explanatory (it's not a bug: old projects
            # have no per-sounding angle → must be reprocessed once).
            self._chk_angw.setText("Pesa per angolo di beam  (riprocessa)")
            self._chk_angw.setToolTip(
                "Non disponibile: il progetto aperto non contiene gli angoli dei\n"
                "beam. Riprocessa la missione dagli HDF5 (tab Configurazione →\n"
                "«Processa → progetto») per abilitare la pesatura per angolo."
            )

    def _on_grid(self):
        st = self._state
        if st.has_point_cloud():
            self._start_grid()
        elif st.has_raw_data():
            self._lbl_progress.setText(
                "Nessun progetto: esegui prima «Processa → progetto» nel tab Config.")
        else:
            self._lbl_progress.setText("Carica prima una missione HDF5 (Tab 1 · Missione).")

    def _start_grid(self):
        self._btn_grid.setEnabled(False)
        self._worker = _GridWorker(
            self._state,
            self._spin_res.value(),
            method=self._method_combo.currentData(),
            fill_gaps=self._chk_fill.isChecked(),
            outlier_k=(self._spin_outlier_k.value()
                       if self._chk_outlier.isChecked() else 0.0),
            angle_weight=self._chk_angw.isChecked(),
            weight_power=self._spin_angw_p.value(),
        )
        self._worker.progress.connect(self._lbl_progress.setText)
        self._worker.done.connect(self._on_grid_done)
        self._worker.error.connect(self._on_grid_error)
        self._worker.start()

    def _on_grid_done(self, data: dict):
        self._grid_data = data
        st = self._state
        st.grid_depth      = data["depth_grid"]
        st.grid_lat        = data["lat_grid"]
        st.grid_lon        = data["lon_grid"]
        st.grid_resolution_m = data["resolution_m"]
        self._origin_lat   = data["mean_lat"]
        self._origin_lon   = float(np.nanmean(data["lon_grid"]))
        self._btn_grid.setEnabled(True)
        self._render_mesh()
        self._rebuild_traj()
        self._signals.grid_ready.emit()
        valid = np.sum(np.isfinite(data["depth_grid"]))
        area  = valid * data["resolution_m"] ** 2
        rows, cols = data["depth_grid"].shape
        _mlabel = {"mean": "media", "median": "mediana",
                   "min": "min", "max": "max"}.get(data.get("method", "mean"), "media")
        fill_line = (f"\nCelle interpolate: {data.get('n_filled', 0):,}"
                     if data.get("filled") else "")
        pct = data.get("pct")
        depth_line = ""
        if pct:
            datum = getattr(self._state, "depth_datum", "MSL")
            depth_line = (f"\nProf ({datum}): {pct[0]:.2f} / {pct[2]:.2f} / {pct[4]:.2f} m  (min/med/max)"
                          f"\n  p1–p99: {pct[1]:.2f}–{pct[3]:.2f} m")
        out_line = (f"\nOutlier scartati: {data.get('n_outliers', 0):,}"
                    if data.get("n_outliers") else "")
        angw_line = (f"\nPeso angolo: cos(θ)^{data.get('weight_power', 2.0):.1f}"
                     if data.get("angle_weighted") else "")
        self._lbl_stats.setText(
            f"Griglia: {cols}×{rows}\n"
            f"Res: {data['resolution_m']:.2f} m  ({_mlabel})\n"
            f"Celle valide: {valid:,}\n"
            f"Area: {area:.0f} m²"
            f"{depth_line}{out_line}{angw_line}{fill_line}"
            f"\nPavimento: quadretti da 10 m"
        )

    def _on_grid_error(self, msg: str):
        self._lbl_progress.setText(f"Errore: {msg}")
        self._btn_grid.setEnabled(True)

    def _render_mesh(self):
        if not _HAS_GL or self._grid_data is None:
            return
        data = self._grid_data
        depth_grid = data["depth_grid"]
        vex = self._vex_slider.value()

        verts, faces, orig_lat, orig_lon = _make_mesh_arrays(
            depth_grid, data["lat_grid"], data["lon_grid"],
            data["mean_lat"], vex
        )
        self._origin_lat = orig_lat
        self._origin_lon = orig_lon

        depth_ravel = depth_grid.ravel()
        valid = np.isfinite(depth_ravel)
        vmin  = float(depth_ravel[valid].min()) if self._chk_auto.isChecked() else self._spin_vmin.value()
        vmax  = float(depth_ravel[valid].max()) if self._chk_auto.isChecked() else self._spin_vmax.value()
        if self._chk_auto.isChecked():
            self._spin_vmin.blockSignals(True)
            self._spin_vmax.blockSignals(True)
            self._spin_vmin.setValue(round(vmin, 1))
            self._spin_vmax.setValue(round(vmax, 1))
            self._spin_vmin.blockSignals(False)
            self._spin_vmax.blockSignals(False)

        self._colorbar.set_range(vmin, vmax, self._cmap_combo.currentData(),
                                 getattr(self._state, "depth_datum", "MSL"))

        rgba = _depth_to_rgba_grid(depth_grid, vmin, vmax, self._cmap_combo.currentData())

        if self._mesh is not None:
            self._view.removeItem(self._mesh)
        if self._chk_shade.isChecked():
            # Shaded: modulate per-vertex colormap colours by the lighting factor
            inten = _shading_intensity(depth_grid, data["resolution_m"], vex)
            vcol = rgba.copy()
            vcol[:, :3] *= inten[:, None]
            np.clip(vcol, 0.0, 1.0, out=vcol)
            # computeNormals=False: we bake the lighting into the colours, so
            # pyqtgraph must NOT compute vertex normals (degenerate hole-faces give
            # zero-length normals → "invalid value in divide" warning).
            self._mesh = gl.GLMeshItem(
                vertexes=verts, faces=faces, vertexColors=vcol,
                smooth=True, computeNormals=False, drawEdges=False,
            )
        else:
            self._mesh = gl.GLMeshItem(
                vertexes=verts, faces=faces, faceColors=rgba[faces[:, 0]],
                smooth=False, drawEdges=False,
            )
        self._view.addItem(self._mesh)
        # Floor reference grid (10 m spacing) placed below the surface → horizontal scale
        self._gl_grid.resetTransform()
        self._gl_grid.translate(0, 0, -vmax * vex - 5)
        self._reset_camera()

    def _recolor(self):
        if not _HAS_GL or self._grid_data is None:
            return
        depth_grid = self._grid_data["depth_grid"]
        valid = np.isfinite(depth_grid.ravel())
        vmin  = self._spin_vmin.value() if not self._chk_auto.isChecked() else float(depth_grid.ravel()[valid].min())
        vmax  = self._spin_vmax.value() if not self._chk_auto.isChecked() else float(depth_grid.ravel()[valid].max())
        rgba = _depth_to_rgba_grid(depth_grid, vmin, vmax, self._cmap_combo.currentData())
        if self._mesh is not None:
            verts, faces, _, _ = _make_mesh_arrays(
                depth_grid, self._grid_data["lat_grid"], self._grid_data["lon_grid"],
                self._grid_data["mean_lat"], self._vex_slider.value()
            )
            self._mesh.setMeshData(
                vertexes=verts, faces=faces,
                faceColors=rgba[faces[:, 0]],
            )

    def _on_auto_toggled(self, checked):
        # Only enable/disable the manual range fields — no live re-render.
        self._spin_vmin.setEnabled(not checked)
        self._spin_vmax.setEnabled(not checked)

    def _on_vex_changed(self, val):
        # Live update of the label only; the view changes on "Applica visualizzazione".
        self._vex_lbl.setText(f"×{val}")

    def _apply_view(self):
        """Apply colormap / range / vertical exaggeration to the current grid."""
        if self._grid_data is None:
            return
        self._render_mesh()
        self._rebuild_traj()

    def _on_traj_toggled(self, _):
        self._rebuild_traj()

    def _rebuild_traj(self):
        if not _HAS_GL:
            return
        if self._traj is not None:
            self._view.removeItem(self._traj)
            self._traj = None
        if not self._chk_traj.isChecked():
            return
        st = self._state
        if st.nav_lat is None:
            return
        valid = np.isfinite(st.nav_lat) & (st.nav_lat != 0.0)
        if not np.any(valid):
            return
        M_LAT = 111320.0
        M_LON = 111320.0 * np.cos(np.radians(self._origin_lat))
        x = (st.nav_lon[valid] - self._origin_lon) * M_LON
        y = (st.nav_lat[valid] - self._origin_lat) * M_LAT
        # Z = drone vertical position. Prefer INS altitude (positive up); fall back
        # to -depth (pressure) if altitude is absent.
        vex = self._vex_slider.value()
        if st.nav_altitude is not None and np.any(np.isfinite(st.nav_altitude)):
            alt = st.nav_altitude[valid]
            z   = np.where(np.isfinite(alt), alt, 0.0) * vex
        else:
            dep = st.nav_depth[valid] if st.nav_depth is not None else np.zeros(x.shape[0])
            dep = np.where(np.isfinite(dep), dep, 0.0)
            z   = -dep * vex
        n = x.shape[0]
        if n > 5000:
            idx = np.linspace(0, n - 1, 5000, dtype=int)
            x, y, z = x[idx], y[idx], z[idx]
        pts = np.column_stack([x, y, z]).astype(np.float32)
        self._traj = gl.GLLinePlotItem(pos=pts, color=(1.0, 0.6, 0.0, 0.9),
                                        width=2.0, antialias=False)
        self._view.addItem(self._traj)

    def _reset_camera(self):
        if not _HAS_GL or self._grid_data is None:
            return
        d = self._grid_data
        M_LAT = 111320.0
        M_LON = 111320.0 * np.cos(np.radians(d["mean_lat"]))
        x_range = (d["lon_max"] - d["lon_min"]) * M_LON
        y_range = (d["lat_max"] - d["lat_min"]) * M_LAT
        dist = max(x_range, y_range) * 1.6
        self._view.opts["distance"] = dist
        self._view.opts["elevation"] = 35
        self._view.opts["azimuth"] = 45
        self._view.update()

    def _top_view(self):
        if _HAS_GL:
            self._view.opts["elevation"] = 89
            self._view.opts["azimuth"] = 0
            self._view.update()

    def cleanup(self):
        if _HAS_GL and hasattr(self, "_view"):
            self._view.clear()
