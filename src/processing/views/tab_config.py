"""
tab_config.py  —  Tab 2: processing configuration.

User sets:
  - Lever arm XYZ (sonar → INS/IMU offset in metres)
  - Roll/pitch stabilization mode (R2Sonic setting)
  - Beam quality filter
  - Beam angle filter
  - Depth range filter

On "Applica e Processa" the georeferencer runs and emits pc_ready.
"""

import numpy as np
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QGroupBox, QLabel, QDoubleSpinBox, QComboBox,
    QCheckBox, QPushButton, QProgressBar, QSizePolicy,
    QFileDialog,
)


# ── Georeferencer worker ──────────────────────────────────────────────────────

class _GeoreferencerWorker(QThread):
    """Applies lever arm + stabilization flag → produces point cloud arrays."""

    progress = Signal(str)
    done     = Signal(str)     # proc_path of the written project
    error    = Signal(str)

    _BLOCK_PINGS = 2000        # flush soundings to disk every N pings

    def __init__(self, state, out_path):
        super().__init__()
        self._st = state
        self._out = out_path
        self._writer = None

    def run(self):
        st = self._st
        try:
            self.progress.emit("Interpolazione nav sui ping…")

            def _safe_interp(x, xp, fp):
                # np.interp propagates NaN in fp; skip NaN entries first.
                # NOTE: np.interp clamps values outside [xp.min(), xp.max()] to
                # the boundary — we guard against this externally via t_nav_min/max.
                ok = np.isfinite(fp)
                if ok.sum() < 2:
                    return np.zeros(len(x), dtype=np.float64)
                return np.interp(x, xp[ok], fp[ok])

            # Compute valid nav time range — pings outside this are clamped by
            # np.interp to the boundary value → wrong positions → must be skipped.
            _nav_pos_ok = np.isfinite(st.nav_lat) & np.isfinite(st.nav_lon)
            if _nav_pos_ok.sum() < 2:
                self.error.emit("Dati di posizione insufficienti: lat/lon tutti NaN nell'HDF5.")
                return
            t_nav_min = float(st.nav_timestamps[_nav_pos_ok].min())
            t_nav_max = float(st.nav_timestamps[_nav_pos_ok].max())

            lat_pp = _safe_interp(st.ping_timestamps, st.nav_timestamps, st.nav_lat)
            lon_pp = _safe_interp(st.ping_timestamps, st.nav_timestamps, st.nav_lon)
            hdg_pp = _safe_interp(st.ping_timestamps, st.nav_timestamps,
                                  st.nav_heading if st.nav_heading is not None
                                  else np.zeros_like(st.nav_timestamps))
            rol_pp = _safe_interp(st.ping_timestamps, st.nav_timestamps,
                                  st.nav_roll if st.nav_roll is not None
                                  else np.zeros_like(st.nav_timestamps))
            pit_pp = _safe_interp(st.ping_timestamps, st.nav_timestamps,
                                  st.nav_pitch if st.nav_pitch is not None
                                  else np.zeros_like(st.nav_timestamps))

            # Altitude (MSL, positive up) interpolated per ping. When available,
            # soundings are referenced to MSL:
            #   depth_below_MSL = beam_depth + lever_z - altitude   (altitude<0 if submerged)
            # With lever_z = 0 the transducer sits at the Phins reference, so this
            # places the whole surface on the same datum as the drone trajectory.
            use_msl = (st.nav_altitude is not None
                       and int(np.isfinite(st.nav_altitude).sum()) >= 2)
            if use_msl:
                alt_pp = _safe_interp(st.ping_timestamps, st.nav_timestamps, st.nav_altitude)
            else:
                alt_pp = np.zeros_like(st.ping_timestamps, dtype=np.float64)

            mean_lat = float(np.nanmean(lat_pp))
            M_LAT = 111320.0
            M_LON = 111320.0 * np.cos(np.radians(mean_lat))

            max_angle_rad = np.radians(st.max_angle_deg)
            stab = st.stab_flag == "stabilized"

            # Lever arm (metres): forward=X, starboard=Y, down=Z
            lx, ly, lz = st.lever_x_m, st.lever_y_m, st.lever_z_m

            from ..processed_store import ProcessedWriter
            self.progress.emit("Georeferenziazione beam → progetto su disco…")
            n_pings = len(st.ping_timestamps)
            writer = ProcessedWriter(self._out)
            self._writer = writer

            # Soundings are flushed to disk in blocks — the full cloud is never in RAM.
            blat = []; blon = []; bdep = []; bpid = []; bang = []
            def _flush():
                if blat:
                    writer.append(np.concatenate(blat), np.concatenate(blon),
                                  np.concatenate(bdep).astype(np.float32),
                                  np.concatenate(bpid).astype(np.uint32),
                                  angle=np.concatenate(bang).astype(np.float32))
                    blat.clear(); blon.clear(); bdep.clear(); bpid.clear(); bang.clear()

            # Diagnostic counters
            n_skip_nav   = 0  # pings with bad nav
            n_skip_nobeam = 0  # pings with 0 valid beams after filters
            n_beams_raw   = 0  # total beam slots examined
            n_beams_geom  = 0  # pass geometry filter (finite + angle)
            n_beams_qual  = 0  # pass quality filter
            n_beams_depth = 0  # pass depth filter

            for i in range(n_pings):
                if i % 500 == 0:
                    self.progress.emit(
                        f"Ping {i:,} / {n_pings:,}  ({100 * i // n_pings} %)"
                    )

                t_ping = st.ping_timestamps[i]
                # Skip pings outside the nav valid time window — np.interp would
                # clamp them to the first/last nav fix, producing false positions.
                if t_ping < t_nav_min or t_ping > t_nav_max:
                    n_skip_nav += 1
                    continue

                lat0 = lat_pp[i];  lon0 = lon_pp[i]
                hdg  = hdg_pp[i];  rol  = rol_pp[i];  pit = pit_pp[i]
                if (lat0 == 0.0 and lon0 == 0.0) or not (np.isfinite(lat0) and np.isfinite(lon0)):
                    n_skip_nav += 1
                    continue

                angle_rad = st.beam_angles_rad[i]
                slant     = st.beam_slant_m[i]

                n_valid = int(st.n_points_per_ping[i]) if st.n_points_per_ping is not None \
                          else slant.shape[0]
                n_beams_raw += n_valid

                valid = (
                    np.isfinite(slant[:n_valid]) & (slant[:n_valid] > 0.0) &
                    np.isfinite(angle_rad[:n_valid]) &
                    (np.abs(angle_rad[:n_valid]) <= max_angle_rad)
                )
                n_beams_geom += int(np.sum(valid))

                if st.quality_filter and st.beam_quality is not None:
                    q = st.beam_quality[i, :n_valid]
                    # Q0 nibble: bit3=phase_detect, bit2=magnitude_detect, bit1-0=reserved
                    # If all quality bytes are 0, Q0 section was absent — skip quality filter
                    if np.any(q != 0):
                        valid = valid & ((q & 0x0C) != 0)
                n_beams_qual += int(np.sum(valid))

                if not np.any(valid):
                    n_skip_nobeam += 1
                    continue

                a = angle_rad[:n_valid][valid]
                r = slant[:n_valid][valid]

                hdg_rad = np.radians(hdg)

                if stab:
                    # Beam angles already in world frame (R2Sonic stabilized)
                    y = r * np.sin(a)   # across-track, starboard +
                    z = r * np.cos(a)   # vertical depth, down +
                else:
                    # Apply roll correction manually
                    rol_rad = np.radians(rol)
                    a_corr  = a - rol_rad   # compensate for roll
                    y = r * np.sin(a_corr)
                    z = r * np.cos(a_corr)

                # Depth filter
                mask_d = (z >= st.min_depth_m) & (z <= st.max_depth_m)
                y = y[mask_d];  z = z[mask_d]
                a_kept = a[mask_d]   # beam angle (sensor frame) of surviving soundings
                if y.size == 0:
                    n_skip_nobeam += 1
                    continue
                n_beams_depth += y.size

                # ── Lever arm (Phins → transducer) rotated by the FULL vehicle
                # attitude (heading + pitch + roll), body(X fwd,Y stbd,Z down)→NED.
                # The hull physically tilts with the waves, so a forward lever also
                # moves vertically (induced heave) — this is independent of the
                # sonar's beam stabilization and must be applied here.
                sin_h = np.sin(hdg_rad);  cos_h = np.cos(hdg_rad)
                pit_rad = np.radians(pit);  rol_rad = np.radians(rol)
                cp = np.cos(pit_rad);  sp = np.sin(pit_rad)
                cr = np.cos(rol_rad);  sr = np.sin(rol_rad)
                north_lever = lx*(cos_h*cp) + ly*(cos_h*sp*sr - sin_h*cr) + lz*(cos_h*sp*cr + sin_h*sr)
                east_lever  = lx*(sin_h*cp) + ly*(sin_h*sp*sr + cos_h*cr) + lz*(sin_h*sp*cr - cos_h*sr)
                down_lever  = lx*(-sp)      + ly*(cp*sr)                  + lz*(cp*cr)

                # Beam across-track (starboard) → N/E rotated by HEADING only, since
                # the swath is already roll/pitch-stabilized by the sonar.
                # Starboard unit vector in NED: N=-sin(h), E=+cos(h).
                north_offset = -y * sin_h + north_lever
                east_offset  =  y * cos_h + east_lever
                depth        = z + down_lever - alt_pp[i]   # +lever_Z(world) −altitude → depth below MSL

                beam_lat = lat0 + north_offset / M_LAT
                beam_lon = lon0 + east_offset  / M_LON

                blat.append(beam_lat)
                blon.append(beam_lon)
                bdep.append(depth)
                bpid.append(np.full(y.size, i, dtype=np.uint32))
                bang.append(a_kept)
                if (i + 1) % self._BLOCK_PINGS == 0:
                    _flush()

            _flush()
            if writer.n_points == 0:
                writer.abort()
                import os as _os
                try:
                    _os.remove(self._out)
                except Exception:
                    pass
                self.error.emit(
                    "Nessun beam valido dopo il filtraggio.\n"
                    f"Ping totali: {n_pings} | nav saltati: {n_skip_nav}\n"
                    f"Beam: {n_beams_raw:,} raw → {n_beams_geom:,} geom → "
                    f"{n_beams_qual:,} qual → {n_beams_depth:,} depth")
                return

            datum = "MSL" if use_msl else "sotto trasd."
            cfg = {"lever_x_m": lx, "lever_y_m": ly, "lever_z_m": lz,
                   "stab_flag": st.stab_flag, "max_angle_deg": st.max_angle_deg,
                   "min_depth_m": st.min_depth_m, "max_depth_m": st.max_depth_m,
                   "quality_filter": st.quality_filter}
            # Store a decimated trajectory inside the project so it can be reopened
            # self-contained (3D views + mission preview draw the track without the
            # source HDF5).
            traj = None
            try:
                if st.nav_lat is not None and st.nav_lon is not None:
                    nnav = st.nav_lat.shape[0]
                    step = max(1, nnav // 8000)
                    traj = {"lat": st.nav_lat[::step], "lon": st.nav_lon[::step]}
                    if st.nav_timestamps is not None:
                        traj["timestamps"] = st.nav_timestamps[::step]
                    if st.nav_altitude is not None:
                        traj["altitude"] = st.nav_altitude[::step]
                    if st.nav_depth is not None:
                        traj["depth"] = st.nav_depth[::step]
            except Exception:
                traj = None
            writer.finalize(datum=datum, config=cfg,
                            source_files=list(st.file_paths or [st.file_path]),
                            trajectory=traj)
            self.progress.emit(
                f"✓ {writer.n_points:,} soundings → progetto  "
                f"({n_pings - n_skip_nav} ping validi; "
                f"{n_beams_raw:,}→{n_beams_geom:,}→{n_beams_qual:,}→{n_beams_depth:,} beam)")
            self.done.emit(self._out)

        except Exception as e:
            import traceback
            try:
                if self._writer is not None:
                    self._writer.abort()
            except Exception:
                pass
            self.error.emit(f"{e}\n{traceback.format_exc()}")


# ── Tab widget ────────────────────────────────────────────────────────────────

class TabConfig(QWidget):

    def __init__(self, state, signals, parent=None):
        super().__init__(parent)
        self._state   = state
        self._signals = signals
        self._worker  = None
        self._build_ui()
        signals.data_loaded.connect(self._on_data_loaded)
        signals.pc_ready.connect(self._on_pc_ready_config)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        # ── Lever arm ──
        grp_lever = QGroupBox("Lever Arm  (trasduttore rispetto al Phins, in metri)")
        fl = QFormLayout(grp_lever)
        fl.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        fl.setLabelAlignment(Qt.AlignRight)

        def _spin(lo, hi, step, dec, suffix, val):
            s = QDoubleSpinBox()
            s.setRange(lo, hi)
            s.setSingleStep(step)
            s.setDecimals(dec)
            s.setSuffix(suffix)
            s.setValue(val)
            s.setFixedWidth(110)
            return s

        self._spin_lx = _spin(-10, 10, 0.01, 3, " m", 0.0)
        self._spin_ly = _spin(-10, 10, 0.01, 3, " m", 0.0)
        self._spin_lz = _spin(-10, 10, 0.01, 3, " m", 0.0)
        fl.addRow("X — avanti (+) / dietro (−):", self._spin_lx)
        fl.addRow("Y — dritta (+) / sinistra (−):", self._spin_ly)
        fl.addRow("Z — basso (+) / alto (−):", self._spin_lz)

        note = QLabel(
            "Convenzione: X = asse longitudinale drone (prua +), "
            "Y = trasversale (dritta +), Z = verticale (basso +)."
        )
        note.setWordWrap(True)
        note.setStyleSheet("font-size: 10px; color: #888; margin-top: 4px;")
        fl.addRow(note)
        root.addWidget(grp_lever)

        # ── Stabilization ──
        grp_stab = QGroupBox("Stabilizzazione R2Sonic")
        fs = QFormLayout(grp_stab)
        fs.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        self._combo_stab = QComboBox()
        self._combo_stab.addItem("Stabilizzato (Roll+Pitch Stabilize ON)", "stabilized")
        self._combo_stab.addItem("Non stabilizzato (angoli in frame sonar)", "unstabilized")
        self._combo_stab.setFixedWidth(340)
        fs.addRow("Modalità beam angles:", self._combo_stab)
        stab_note = QLabel(
            "Stabilizzato: il R2Sonic compensa roll/pitch internamente → "
            "beam_angle è già in frame world. "
            "Non stabilizzato: applica correzione roll manuale."
        )
        stab_note.setWordWrap(True)
        stab_note.setStyleSheet("font-size: 10px; color: #888; margin-top: 4px;")
        fs.addRow(stab_note)
        root.addWidget(grp_stab)

        # ── Beam filters ──
        grp_filt = QGroupBox("Filtri Beam")
        ff = QFormLayout(grp_filt)
        ff.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        self._spin_angle  = _spin(10, 80, 5, 0, " °", 65.0)
        self._spin_dmin   = _spin(0,  500, 0.5, 1, " m", 0.0)
        self._spin_dmax   = _spin(0,  500, 0.5, 1, " m", 300.0)
        self._chk_quality = QCheckBox("Scarta beam senza detection (quality nibble = 0)")
        self._chk_quality.setChecked(True)
        ff.addRow("Max angolo nadir:", self._spin_angle)
        ff.addRow("Prof. min (sotto trasd.):", self._spin_dmin)
        ff.addRow("Prof. max (sotto trasd.):", self._spin_dmax)
        ff.addRow(self._chk_quality)
        _fnote = QLabel(
            "Filtri sul dato multibeam grezzo, nel frame del SENSORE\n"
            "(profondità sotto il trasduttore). Il riferimento a MSL\n"
            "(altitude) è applicato DOPO il filtraggio."
        )
        _fnote.setStyleSheet("font-size: 10px; color: #888;")
        _fnote.setWordWrap(True)
        ff.addRow(_fnote)
        root.addWidget(grp_filt)

        # ── Process button ──
        btn_row = QHBoxLayout()
        self._btn_process = QPushButton("▶  Processa → progetto (.proc.h5)")
        self._btn_process.setMinimumHeight(40)
        self._btn_process.setEnabled(False)
        self._btn_process.clicked.connect(self._on_process)
        btn_row.addWidget(self._btn_process)
        btn_row.addStretch()
        root.addLayout(btn_row)

        self._lbl_status = QLabel("")
        self._lbl_status.setStyleSheet("font-size: 11px; color: #aaa;")
        root.addWidget(self._lbl_status)

        root.addStretch()

    # ── Slots ─────────────────────────────────────────────────────────────────

    def _on_data_loaded(self):
        self._btn_process.setEnabled(True)
        self._lbl_status.setText("Dati pronti — configura le correzioni e premi ▶.")

    def _load_params_from_state(self):
        """Reflect the state's processing parameters in the widgets (e.g. after
        reopening a project, to show how it was processed)."""
        st = self._state
        self._spin_lx.setValue(getattr(st, "lever_x_m", 0.0))
        self._spin_ly.setValue(getattr(st, "lever_y_m", 0.0))
        self._spin_lz.setValue(getattr(st, "lever_z_m", 0.0))
        idx = self._combo_stab.findData(getattr(st, "stab_flag", "stabilized"))
        if idx >= 0:
            self._combo_stab.setCurrentIndex(idx)
        self._spin_angle.setValue(getattr(st, "max_angle_deg", 65.0))
        self._spin_dmin.setValue(getattr(st, "min_depth_m", 0.0))
        self._spin_dmax.setValue(getattr(st, "max_depth_m", 300.0))
        self._chk_quality.setChecked(bool(getattr(st, "quality_filter", True)))

    def _on_pc_ready_config(self):
        # A project is loaded. Show the parameters it was processed with.
        self._load_params_from_state()
        if self._state.has_raw_data():
            # Soundings came from the current raw mission → re-processing is possible.
            self._btn_process.setEnabled(True)
            self._lbl_status.setText("Progetto generato — puoi riprocessare con parametri diversi.")
        else:
            # Project-only session: no source data in memory → nothing to re-process.
            self._btn_process.setEnabled(False)
            self._lbl_status.setText(
                "Progetto riaperto (sola lettura dei parametri).\n"
                "Per riprocessare con parametri diversi, riapri i file HDF5 di origine.")

    def _on_process(self):
        if not self._state.has_raw_data():
            return

        # Default project name/location from the first source HDF5.
        import os
        src = (self._state.file_paths or [self._state.file_path or ""])[0]
        if src:
            base = os.path.splitext(os.path.basename(src))[0]
            default = os.path.join(os.path.dirname(src), base + ".proc.h5")
        else:
            default = "progetto.proc.h5"
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Salva progetto analizzato", default,
            "Progetto soundings (*.proc.h5);;HDF5 (*.h5)")
        if not out_path:
            return
        if not out_path.lower().endswith(".h5"):
            out_path += ".proc.h5"

        self._save_to_state()
        self._btn_process.setEnabled(False)
        self._lbl_status.setText("Georeferenziazione in corso…")

        self._worker = _GeoreferencerWorker(self._state, out_path)
        self._worker.progress.connect(self._lbl_status.setText)
        self._worker.done.connect(self._on_done)
        self._worker.error.connect(self._on_error)
        self._worker.start()

    def _on_done(self, proc_path: str):
        from ..processed_store import ProcessedReader
        st = self._state
        st.proc_path = proc_path
        try:
            r = ProcessedReader(proc_path)
            st.proc_n_points = r.n_points
            st.proc_bbox = (r.lat_min, r.lat_max, r.lon_min, r.lon_max)
            st.depth_datum = r.datum
            r.close()
        except Exception as e:
            st.proc_n_points = 0
            st.proc_bbox = None
            self._lbl_status.setText(f"Errore apertura progetto: {e}")
            self._btn_process.setEnabled(True)
            return
        prev = self._lbl_status.text()
        self._lbl_status.setText(f"✓  progetto su disco  |  {prev}")
        self._btn_process.setEnabled(True)
        self._signals.pc_ready.emit()

    def _on_error(self, msg: str):
        self._lbl_status.setText(f"Errore: {msg}")
        self._btn_process.setEnabled(True)

    def _save_to_state(self):
        st = self._state
        st.lever_x_m   = self._spin_lx.value()
        st.lever_y_m   = self._spin_ly.value()
        st.lever_z_m   = self._spin_lz.value()
        st.stab_flag   = self._combo_stab.currentData()
        st.max_angle_deg = self._spin_angle.value()
        st.min_depth_m   = self._spin_dmin.value()
        st.max_depth_m   = self._spin_dmax.value()
        st.quality_filter = self._chk_quality.isChecked()
