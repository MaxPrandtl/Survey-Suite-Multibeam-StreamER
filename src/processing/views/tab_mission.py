"""
tab_mission.py  —  Tab 1: file overview + HDF5 data loading + mini trajectory.

Reads HDF5 /navigation and /bathymetry metadata, shows:
  - File info (path, size, creation date)
  - Mission stats (duration, n° ping, nav source, depth range, sound speed)
  - Mini 2D trajectory plot (PyQtGraph, lat/lon)
  - "Carica dati" button → loads arrays into ProcessingState and emits data_loaded
"""

import os
import datetime

import numpy as np
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QPushButton, QFormLayout, QSplitter,
    QScrollArea, QProgressBar, QFrame,
)

try:
    import pyqtgraph as pg
    _HAS_PG = True
except ImportError:
    _HAS_PG = False

try:
    import h5py
    _HAS_H5PY = True
except ImportError:
    _HAS_H5PY = False


# ── Background loader ─────────────────────────────────────────────────────────

class _H5LoadWorker(QThread):
    """Loads nav + bathy arrays from HDF5 in background."""

    progress = Signal(str)
    done     = Signal(dict)   # keys: nav_*, ping_*, beam_*, etc.
    error    = Signal(str)

    def __init__(self, paths):
        super().__init__()
        # Accept a single path (str) or a list of parts to concatenate.
        self._paths = [paths] if isinstance(paths, str) else list(paths)

    def run(self):
        if not _HAS_H5PY:
            self.error.emit("h5py non installato — pip install h5py")
            return
        try:
            nav_keys = [("nav_timestamps", "timestamps"), ("nav_lat", "latitude"),
                        ("nav_lon", "longitude"), ("nav_heading", "heading_deg"),
                        ("nav_roll", "roll_deg"), ("nav_pitch", "pitch_deg"),
                        ("nav_depth", "depth_m"), ("nav_altitude", "altitude_m")]
            bth_keys = [("ping_timestamps", "rx_timestamps"),
                        ("beam_angles_rad", "beam_angles"),
                        ("beam_slant_m", "beam_depths"),
                        ("beam_quality", "beam_quality"),
                        ("n_points_per_ping", "n_points"),
                        ("sound_speed_mps", "sound_speed")]
            _beam2d = ("beam_angles_rad", "beam_slant_m", "beam_quality")

            acc     = {k: [] for k, _ in nav_keys + bth_keys}
            present = {k: True for k, _ in nav_keys + bth_keys}
            n = len(self._paths)
            max_beams = 0

            for fi, path in enumerate(self._paths):
                self.progress.emit(
                    f"Lettura parte {fi + 1}/{n}: {os.path.basename(path)}…")
                with h5py.File(path, "r") as f:
                    nav   = f["/navigation"]
                    bathy = f["/bathymetry"]
                    for key, ds in nav_keys:
                        if ds in nav:
                            acc[key].append(nav[ds][:])
                        else:
                            present[key] = False
                    for key, ds in bth_keys:
                        if ds in bathy:
                            arr = bathy[ds][:]
                            if key in _beam2d and arr.ndim == 2:
                                max_beams = max(max_beams, arr.shape[1])
                            acc[key].append(arr)
                        else:
                            present[key] = False

            def _pad2d(a, nb, fill):
                if a.ndim != 2 or a.shape[1] == nb:
                    return a
                out = np.full((a.shape[0], nb), fill, dtype=a.dtype)
                out[:, :a.shape[1]] = a
                return out

            self.progress.emit("Concatenazione parti…" if n > 1 else "Lettura…")
            data = {}
            for key, _ in nav_keys + bth_keys:
                if not present[key] or not acc[key]:
                    data[key] = None
                    continue
                parts = acc[key]
                # Beam arrays may differ in beam count between parts → pad to max.
                if key in ("beam_angles_rad", "beam_slant_m"):
                    parts = [_pad2d(a, max_beams, np.nan) for a in parts]
                elif key == "beam_quality":
                    parts = [_pad2d(a, max_beams, 0) for a in parts]
                data[key] = (np.concatenate(parts, axis=0)
                             if len(parts) > 1 else parts[0])

            self.progress.emit("Completato.")
            self.done.emit(data)
        except Exception as e:
            import traceback
            self.error.emit(f"{e}\n{traceback.format_exc()}")


# ── Tab widget ────────────────────────────────────────────────────────────────

class TabMission(QWidget):

    def __init__(self, state, signals, parent=None):
        super().__init__(parent)
        self._state   = state
        self._signals = signals
        self._worker  = None
        self._build_ui()

        # React to file loaded event
        signals.file_loaded.connect(self._on_file_loaded)

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Horizontal)
        root.addWidget(splitter)

        # ── Left: info panel ──
        left = QWidget()
        left.setMinimumWidth(320)
        left.setMaximumWidth(400)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(12, 12, 12, 12)
        lv.setSpacing(10)
        splitter.addWidget(left)

        # File info group
        grp_file = QGroupBox("File")
        ff = QFormLayout(grp_file)
        ff.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self._lbl_path     = QLabel("—")
        self._lbl_path.setWordWrap(True)
        self._lbl_path.setStyleSheet("font-size: 11px;")
        self._lbl_size     = QLabel("—")
        self._lbl_modified = QLabel("—")
        self._lbl_type     = QLabel("—")
        ff.addRow("Percorso:", self._lbl_path)
        ff.addRow("Dimensione:", self._lbl_size)
        ff.addRow("Modificato:", self._lbl_modified)
        ff.addRow("Tipo:", self._lbl_type)
        lv.addWidget(grp_file)

        # Mission stats group
        grp_mission = QGroupBox("Missione")
        fm = QFormLayout(grp_mission)
        fm.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self._lbl_start     = QLabel("—")
        self._lbl_duration  = QLabel("—")
        self._lbl_n_nav     = QLabel("—")
        self._lbl_n_pings   = QLabel("—")
        self._lbl_n_beams   = QLabel("—")
        self._lbl_depth_rng = QLabel("—")
        self._lbl_svp       = QLabel("—")
        fm.addRow("Inizio:", self._lbl_start)
        fm.addRow("Durata:", self._lbl_duration)
        fm.addRow("Record nav:", self._lbl_n_nav)
        fm.addRow("Ping:", self._lbl_n_pings)
        fm.addRow("Beam/ping:", self._lbl_n_beams)
        fm.addRow("Depth range:", self._lbl_depth_rng)
        fm.addRow("Sound speed:", self._lbl_svp)
        lv.addWidget(grp_mission)

        # Load button + progress
        self._btn_load = QPushButton("⬇  Carica dati per processing")
        self._btn_load.setEnabled(False)
        self._btn_load.setMinimumHeight(36)
        self._btn_load.clicked.connect(self._on_load)
        lv.addWidget(self._btn_load)

        self._lbl_load_status = QLabel("")
        self._lbl_load_status.setStyleSheet("font-size: 11px; color: #aaa;")
        lv.addWidget(self._lbl_load_status)

        # ── Inspector (populated after load) ──
        self._grp_insp = QGroupBox("Inspector dati")
        fi = QFormLayout(self._grp_insp)
        fi.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        fi.setSpacing(4)

        def _insp_lbl():
            l = QLabel("—")
            l.setStyleSheet("font-size: 11px;")
            return l

        self._insp_nav_total   = _insp_lbl()
        self._insp_nav_pos     = _insp_lbl()   # valid lat/lon
        self._insp_nav_hdg     = _insp_lbl()   # valid heading
        self._insp_nav_trange  = _insp_lbl()   # time range
        self._insp_son_total   = _insp_lbl()   # total pings
        self._insp_son_beams   = _insp_lbl()   # beams/ping stats
        self._insp_son_trange  = _insp_lbl()   # time range sonar
        self._insp_overlap     = _insp_lbl()   # pings within nav window
        self._insp_quality     = _insp_lbl()   # beam quality coverage
        self._insp_roll        = _insp_lbl()   # roll stats

        fi.addRow("— NAV —", QLabel(""))
        fi.addRow("Record totali:", self._insp_nav_total)
        fi.addRow("Lat/Lon validi:", self._insp_nav_pos)
        fi.addRow("Heading valido:", self._insp_nav_hdg)
        fi.addRow("Range temporale:", self._insp_nav_trange)
        fi.addRow("— SONAR —", QLabel(""))
        fi.addRow("Ping totali:", self._insp_son_total)
        fi.addRow("Beam/ping:", self._insp_son_beams)
        fi.addRow("Range temporale:", self._insp_son_trange)
        fi.addRow("— SYNC —", QLabel(""))
        fi.addRow("Ping in finestra nav:", self._insp_overlap)
        fi.addRow("Quality beam (Q0):", self._insp_quality)
        fi.addRow("Roll max:", self._insp_roll)

        self._grp_insp.setVisible(False)
        lv.addWidget(self._grp_insp)

        lv.addStretch()

        # ── Right: tabbed plots ──
        from PySide6.QtWidgets import QTabWidget
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(4, 4, 4, 4)
        splitter.addWidget(right)

        if _HAS_PG:
            self._right_tabs = QTabWidget()
            self._right_tabs.setDocumentMode(True)

            # ── Tab A: 2D trajectory ──
            traj_w = pg.PlotWidget()
            traj_w.setBackground("#1a1a2e")
            traj_w.setLabel("left",   "Latitudine",  units="°")
            traj_w.setLabel("bottom", "Longitudine", units="°")
            traj_w.showGrid(x=True, y=True, alpha=0.3)
            traj_w.setAspectLocked(True)
            self._plot   = traj_w
            self._scatter = pg.ScatterPlotItem(
                size=2, pen=None,
                brush=pg.mkBrush(80, 160, 255, 180)
            )
            traj_w.addItem(self._scatter)
            self._right_tabs.addTab(traj_w, "Traiettoria")

            # ── Tab B: Phins time series (selectable channels) ──
            from PySide6.QtWidgets import QListWidget, QAbstractItemView
            ts_container = QWidget()
            ts_lay = QHBoxLayout(ts_container)
            ts_lay.setContentsMargins(4, 4, 4, 4)
            ts_lay.setSpacing(6)

            # Left: channel list
            self._ts_channel_list = QListWidget()
            self._ts_channel_list.setFixedWidth(200)
            self._ts_channel_list.setSelectionMode(
                QAbstractItemView.SelectionMode.MultiSelection
            )
            self._ts_channel_list.setStyleSheet("font-size: 11px;")
            self._ts_channel_list.itemSelectionChanged.connect(self._on_ts_selection)
            ts_lay.addWidget(self._ts_channel_list)

            # Right: plot area (dynamic subplots)
            self._ts_plot_area = pg.GraphicsLayoutWidget()
            self._ts_plot_area.setBackground("#1a1a2e")
            ts_lay.addWidget(self._ts_plot_area, stretch=1)

            # Internal state
            self._ts_nav_ts   = None   # relative timestamps (float64), FULL rate
            self._ts_nav_data = {}     # {dataset_name: np.ndarray} raw, NaN intact
            self._ts_nav_rate = {}     # {dataset_name: effective Hz of valid samples}

            self._right_tabs.addTab(ts_container, "Time Series Phins")
            rv.addWidget(self._right_tabs)
        else:
            lbl = QLabel("pyqtgraph non installato — pip install pyqtgraph")
            lbl.setAlignment(Qt.AlignCenter)
            rv.addWidget(lbl)

        splitter.setSizes([340, 1060])

    # ── Slots ─────────────────────────────────────────────────────────────────

    def _on_file_loaded(self, path: str):
        if not os.path.isfile(path):
            return

        # File info
        size_mb = os.path.getsize(path) / 1e6
        mtime   = datetime.datetime.fromtimestamp(os.path.getmtime(path))
        ext     = os.path.splitext(path)[1].lower()
        kind    = "HDF5 (parsato)" if ext in (".h5", ".hdf5") else "RAW (grezzo)"

        self._lbl_path.setText(path)
        self._lbl_size.setText(f"{size_mb:.1f} MB")
        self._lbl_modified.setText(mtime.strftime("%Y-%m-%d  %H:%M"))
        self._lbl_type.setText(kind)

        # For HDF5: read lightweight metadata without loading full arrays
        if ext in (".h5", ".hdf5") and _HAS_H5PY:
            self._read_hdf5_metadata(path)
        else:
            self._lbl_start.setText("— (RAW: carica dati prima)")

        self._btn_load.setEnabled(ext in (".h5", ".hdf5") and _HAS_H5PY)
        if ext not in (".h5", ".hdf5"):
            self._lbl_load_status.setText(
                "RAW: il processing avviene tramite analyzer.exe (Tab 3)."
            )

    def _read_hdf5_metadata(self, path: str):
        """Read only scalars/shapes — fast, no full array load."""
        try:
            with h5py.File(path, "r") as f:
                nav_ts = f["/navigation/timestamps"]
                n_nav  = nav_ts.shape[0]
                if n_nav > 0:
                    t0  = float(nav_ts[0])
                    t1  = float(nav_ts[-1])
                    dur = t1 - t0
                    start_dt = datetime.datetime.fromtimestamp(t0)
                    self._lbl_start.setText(start_dt.strftime("%Y-%m-%d  %H:%M:%S"))
                    h, m, s = int(dur // 3600), int((dur % 3600) // 60), int(dur % 60)
                    self._lbl_duration.setText(f"{h:02d}:{m:02d}:{s:02d}")
                self._lbl_n_nav.setText(f"{n_nav:,}")

                bathy = f["/bathymetry"]
                n_pings = bathy["rx_timestamps"].shape[0]
                n_beams = bathy["beam_depths"].shape[1] if bathy["beam_depths"].ndim == 2 else 0
                self._lbl_n_pings.setText(f"{n_pings:,}")
                self._lbl_n_beams.setText(f"{n_beams}")

                # Depth range: sample first N pings for speed
                sample = min(500, n_pings)
                depths = bathy["beam_depths"][:sample, :]
                valid  = depths[np.isfinite(depths) & (depths > 0)]
                if valid.size > 0:
                    self._lbl_depth_rng.setText(
                        f"{float(valid.min()):.1f} – {float(valid.max()):.1f} m"
                    )

                # Sound speed stats
                if "sound_speed" in bathy:
                    svp = bathy["sound_speed"][:sample]
                    svp = svp[np.isfinite(svp) & (svp > 0)]
                    if svp.size > 0:
                        self._lbl_svp.setText(
                            f"{float(svp.mean()):.1f} m/s  "
                            f"(min {float(svp.min()):.1f} · max {float(svp.max()):.1f})"
                        )

                # Mini trajectory + time series
                if _HAS_PG:
                    nav_ts  = f["/navigation/timestamps"][:]
                    # Trajectory across ALL loaded parts (not just the first)
                    lat_parts, lon_parts = [], []
                    for _p in (self._state.file_paths or [path]):
                        with h5py.File(_p, "r") as _fp:
                            _la = _fp["/navigation/latitude"][:]
                            _lo = _fp["/navigation/longitude"][:]
                            _m  = np.isfinite(_la) & np.isfinite(_lo) & (_la != 0.0)
                            if np.any(_m):
                                lat_parts.append(_la[_m])
                                lon_parts.append(_lo[_m])
                    if lat_parts:
                        lat_all = np.concatenate(lat_parts)
                        lon_all = np.concatenate(lon_parts)
                        idx = np.linspace(0, lat_all.size - 1,
                                          min(4000, lat_all.size), dtype=int)
                        self._scatter.setData(x=lon_all[idx].tolist(),
                                              y=lat_all[idx].tolist())
                        self._plot.autoRange()

                    # Time series — load ALL 1-D float nav channels at FULL rate.
                    # No decimation, no interpolation: the user must see the raw
                    # samples exactly as recorded, with the true sample rate and
                    # the real gaps (absent frames = NaN = no point drawn).
                    if _HAS_PG and hasattr(self, "_ts_channel_list"):
                        from PySide6.QtWidgets import QListWidgetItem
                        t0  = float(nav_ts[0])  if n_nav > 0 else 0.0
                        t1  = float(nav_ts[-1]) if n_nav > 0 else 0.0
                        dur = max(t1 - t0, 1e-9)
                        self._ts_nav_ts = (nav_ts - t0).astype(np.float64)

                        self._ts_nav_data = {}
                        self._ts_nav_rate = {}
                        nav_grp = f["/navigation"]
                        for name in sorted(nav_grp.keys()):
                            if name == "timestamps":
                                continue
                            ds = nav_grp[name]
                            if ds.ndim != 1 or not np.issubdtype(ds.dtype, np.floating):
                                continue
                            arr = ds[:]
                            n_fin = int(np.isfinite(arr).sum())
                            if n_fin == 0:
                                continue   # channel absent in whole mission
                            self._ts_nav_data[name] = arr.astype(np.float64)
                            # Effective rate = how often this block actually arrives,
                            # measured only over the frames where it is present.
                            self._ts_nav_rate[name] = n_fin / dur

                        self._ts_channel_list.blockSignals(True)
                        self._ts_channel_list.clear()
                        for name in self._ts_nav_data:
                            hz = self._ts_nav_rate[name]
                            it = QListWidgetItem(f"{name}   ·   {hz:.1f} Hz")
                            it.setData(Qt.UserRole, name)
                            self._ts_channel_list.addItem(it)
                        self._ts_channel_list.blockSignals(False)

                        # Pre-select common channels if present
                        _defaults = ["heading_deg", "roll_deg", "pitch_deg", "depth_m"]
                        for i in range(self._ts_channel_list.count()):
                            item = self._ts_channel_list.item(i)
                            if item.data(Qt.UserRole) in _defaults:
                                item.setSelected(True)
                        self._on_ts_selection()

        except Exception as e:
            self._lbl_load_status.setText(f"Errore lettura metadati: {e}")

    def _on_load(self):
        """Load full arrays into ProcessingState (background thread)."""
        if not self._state.has_file():
            return
        self._btn_load.setEnabled(False)
        self._lbl_load_status.setText("Caricamento in corso…")

        self._worker = _H5LoadWorker(self._state.file_paths or [self._state.file_path])
        self._worker.progress.connect(self._lbl_load_status.setText)
        self._worker.done.connect(self._on_load_done)
        self._worker.error.connect(self._on_load_error)
        self._worker.start()

    def _on_load_done(self, data: dict):
        st = self._state
        st.nav_timestamps     = data.get("nav_timestamps")
        st.nav_lat            = data.get("nav_lat")
        st.nav_lon            = data.get("nav_lon")
        st.nav_heading        = data.get("nav_heading")
        st.nav_roll           = data.get("nav_roll")
        st.nav_pitch          = data.get("nav_pitch")
        st.nav_depth          = data.get("nav_depth")
        st.nav_altitude       = data.get("nav_altitude")
        st.ping_timestamps    = data.get("ping_timestamps")
        st.beam_angles_rad    = data.get("beam_angles_rad")
        st.beam_slant_m       = data.get("beam_slant_m")
        st.beam_quality       = data.get("beam_quality")
        st.n_points_per_ping  = data.get("n_points_per_ping")
        st.sound_speed_mps    = data.get("sound_speed_mps")

        n_pings = st.ping_timestamps.shape[0] if st.ping_timestamps is not None else 0
        n_nav   = st.nav_timestamps.shape[0]  if st.nav_timestamps  is not None else 0
        self._lbl_load_status.setText(
            f"✓  {n_nav:,} record nav · {n_pings:,} ping caricati."
        )
        self._btn_load.setEnabled(False)
        self._populate_inspector(st)
        self._signals.data_loaded.emit()

    def _populate_inspector(self, st):
        """Compute and display data quality stats after full load."""
        import datetime as _dt

        def _fmt_ts(t):
            try:
                return _dt.datetime.fromtimestamp(float(t)).strftime("%H:%M:%S")
            except Exception:
                return "?"

        # ── NAV ──
        nav_ts  = st.nav_timestamps
        nav_lat = st.nav_lat
        nav_lon = st.nav_lon
        nav_hdg = st.nav_heading
        nav_rol = st.nav_roll

        n_nav = len(nav_ts) if nav_ts is not None else 0
        self._insp_nav_total.setText(f"{n_nav:,}")

        if nav_lat is not None and n_nav > 0:
            pos_ok = np.isfinite(nav_lat) & np.isfinite(nav_lon)
            n_pos  = int(pos_ok.sum())
            pct    = 100 * n_pos / max(n_nav, 1)
            color  = "#4c4" if pct > 90 else ("#fc0" if pct > 50 else "#f44")
            self._insp_nav_pos.setText(
                f"<span style='color:{color}'>{n_pos:,} / {n_nav:,}  ({pct:.0f}%)</span>"
            )
            self._insp_nav_pos.setTextFormat(Qt.RichText)

            if n_pos >= 2:
                t_pos = nav_ts[pos_ok]
                self._insp_nav_trange.setText(
                    f"{_fmt_ts(t_pos[0])}  →  {_fmt_ts(t_pos[-1])}"
                )
        else:
            self._insp_nav_pos.setText("nessun dato")

        if nav_hdg is not None:
            hdg_ok = np.isfinite(nav_hdg)
            pct_h  = 100 * hdg_ok.sum() / max(n_nav, 1)
            self._insp_nav_hdg.setText(
                f"{int(hdg_ok.sum()):,} / {n_nav:,}  ({pct_h:.0f}%)"
            )

        if nav_rol is not None:
            rol_ok = nav_rol[np.isfinite(nav_rol)]
            if rol_ok.size > 0:
                self._insp_roll.setText(
                    f"max {float(np.abs(rol_ok).max()):.1f}°  "
                    f"(mean {float(np.abs(rol_ok).mean()):.1f}°)"
                )

        # ── SONAR ──
        ping_ts = st.ping_timestamps
        n_pts   = st.n_points_per_ping

        n_pings = len(ping_ts) if ping_ts is not None else 0
        self._insp_son_total.setText(f"{n_pings:,}")

        if ping_ts is not None and n_pings > 0:
            self._insp_son_trange.setText(
                f"{_fmt_ts(ping_ts[0])}  →  {_fmt_ts(ping_ts[-1])}"
            )

        if n_pts is not None and n_pings > 0:
            pts = n_pts.astype(np.float32)
            pts = pts[pts > 0]
            if pts.size > 0:
                self._insp_son_beams.setText(
                    f"min {int(pts.min())}  mean {float(pts.mean()):.0f}  "
                    f"max {int(pts.max())}"
                )

        # ── SYNC: pings inside nav valid window ──
        if (nav_lat is not None and nav_ts is not None and
                ping_ts is not None and n_pings > 0):
            pos_ok2 = np.isfinite(nav_lat) & np.isfinite(nav_lon)
            if pos_ok2.sum() >= 2:
                t_min = float(nav_ts[pos_ok2].min())
                t_max = float(nav_ts[pos_ok2].max())
                in_win = np.sum((ping_ts >= t_min) & (ping_ts <= t_max))
                pct_in = 100 * in_win / max(n_pings, 1)
                color  = "#4c4" if pct_in > 90 else ("#fc0" if pct_in > 50 else "#f44")
                self._insp_overlap.setText(
                    f"<span style='color:{color}'>"
                    f"{int(in_win):,} / {n_pings:,}  ({pct_in:.0f}%)</span>"
                )
                self._insp_overlap.setTextFormat(Qt.RichText)
            else:
                self._insp_overlap.setText("nav pos non valida")

        # ── QUALITY ──
        bq = st.beam_quality
        if bq is not None and n_pings > 0 and n_pts is not None:
            total_beams = int(n_pts.sum())
            # Count beams where Q0 nibble has at least phase or magnitude detection
            has_qual_data = False
            detected = 0
            sample_pings = min(n_pings, 500)
            sample_beams = 0
            sample_det   = 0
            for i in range(sample_pings):
                nv = int(n_pts[i])
                if nv == 0:
                    continue
                q = bq[i, :nv]
                if np.any(q != 0):
                    has_qual_data = True
                sample_beams += nv
                sample_det   += int(np.sum((q & 0x0C) != 0))
            if not has_qual_data:
                self._insp_quality.setText("Q0 assente (tutti 0) — filtro disabilitato")
            elif sample_beams > 0:
                pct_q = 100 * sample_det / sample_beams
                color = "#4c4" if pct_q > 80 else ("#fc0" if pct_q > 50 else "#f44")
                self._insp_quality.setText(
                    f"<span style='color:{color}'>"
                    f"{pct_q:.0f}% beam con detection  "
                    f"(campione {sample_pings} ping)</span>"
                )
                self._insp_quality.setTextFormat(Qt.RichText)
        else:
            self._insp_quality.setText("nessun dato qualità")

        self._grp_insp.setVisible(True)

    def _on_load_error(self, msg: str):
        self._lbl_load_status.setText(f"Errore: {msg}")
        self._btn_load.setEnabled(True)

    def _on_ts_selection(self):
        """Rebuild time series subplots from the currently selected channels."""
        if not _HAS_PG or not hasattr(self, "_ts_plot_area"):
            return
        if self._ts_nav_ts is None:
            return

        selected = [
            self._ts_channel_list.item(i).data(Qt.UserRole)
            for i in range(self._ts_channel_list.count())
            if self._ts_channel_list.item(i).isSelected()
        ]
        if not selected:
            return

        _COLORS = ["#4af", "#f84", "#4f4", "#a4f", "#fa4", "#f4a",
                   "#4fa", "#44f", "#f44", "#af4"]

        self._ts_plot_area.clear()
        ref_plot = None
        for row, name in enumerate(selected):
            arr = self._ts_nav_data.get(name)
            if arr is None:
                continue
            color = _COLORS[row % len(_COLORS)]
            hz    = self._ts_nav_rate.get(name, 0.0)
            fin   = np.isfinite(arr)
            n_fin = int(fin.sum())
            plot  = self._ts_plot_area.addPlot(
                row=row, col=0,
                title=f"{name}   —   {hz:.1f} Hz   ·   {n_fin:,} campioni validi"
            )
            plot.showGrid(x=True, y=True, alpha=0.25)
            plot.setLabel("left", name)
            # Invert Y for depth-like channels
            if "depth" in name.lower() or "altitude" in name.lower():
                plot.invertY(True)
            # RAW samples as points — NO line, NO interpolation.
            # Each dot is one recorded value; frames where the block was absent
            # (NaN) simply have no dot, so real gaps show up as empty space.
            plot.plot(
                x=self._ts_nav_ts[fin], y=arr[fin],
                pen=None, symbol="o", symbolSize=3,
                symbolBrush=color, symbolPen=None,
            )
            if ref_plot is None:
                ref_plot = plot
                plot.setLabel("bottom", "t (s)")
            else:
                plot.setXLink(ref_plot)
