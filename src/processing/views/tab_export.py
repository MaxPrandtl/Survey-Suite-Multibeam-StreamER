"""
tab_export.py  —  Tab 5: export processed data.

Exports:
  - XYZ ASCII  (lon lat depth) — from point cloud or grid
  - GeoTIFF    (EPSG:4326, float32) — from grid only
  Future: BAG (ISO bathymetric standard)
"""

import os
import numpy as np
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QGroupBox, QLabel, QPushButton, QFileDialog,
    QMessageBox, QRadioButton, QButtonGroup, QCheckBox,
)


# ── Export worker (avoids blocking the UI on large datasets) ──────────────────

class _ExportWorker(QThread):
    done  = Signal(str)
    error = Signal(str)

    def __init__(self, kind: str, path: str, state):
        super().__init__()
        self._kind  = kind
        self._path  = path
        self._state = state

    def run(self):
        try:
            if self._kind == "xyz_pc":
                self._export_xyz_pointcloud()
            elif self._kind == "xyz_grid":
                self._export_xyz_grid()
            elif self._kind == "geotiff":
                self._export_geotiff()
            self.done.emit(self._path)
        except Exception as e:
            import traceback
            self.error.emit(f"{e}\n{traceback.format_exc()}")

    def _export_xyz_pointcloud(self):
        st = self._state
        from ..processed_store import ProcessedReader
        reader = ProcessedReader(st.proc_path)
        try:
            with open(self._path, "w", encoding="utf-8") as fh:
                fh.write("# lon lat depth_m\n")
                for lat, lon, dep in reader.iter_chunks():
                    ok = np.isfinite(dep) & np.isfinite(lat) & np.isfinite(lon)
                    block = np.column_stack([lon[ok].astype(np.float64),
                                             lat[ok].astype(np.float64),
                                             dep[ok].astype(np.float64)])
                    np.savetxt(fh, block, fmt="%.8f %.8f %.4f")
        finally:
            reader.close()

    def _export_xyz_grid(self):
        st = self._state
        valid = np.isfinite(st.grid_depth)
        lons  = st.grid_lon[valid]
        lats  = st.grid_lat[valid]
        deps  = st.grid_depth[valid]
        data  = np.column_stack([lons.astype(np.float64),
                                  lats.astype(np.float64),
                                  deps.astype(np.float64)])
        np.savetxt(self._path, data, fmt="%.8f %.8f %.4f",
                   header="lon lat depth_m", comments="# ")

    def _export_geotiff(self):
        try:
            import rasterio
            from rasterio.transform import from_bounds
            from rasterio.crs import CRS
        except ImportError:
            raise ImportError("rasterio non installato — pip install rasterio")

        st = self._state
        data = np.flipud(st.grid_depth)   # row 0 = north
        nrows, ncols = data.shape

        lat_min = float(st.grid_lat.min())
        lat_max = float(st.grid_lat.max())
        lon_min = float(st.grid_lon.min())
        lon_max = float(st.grid_lon.max())

        transform = from_bounds(lon_min, lat_min, lon_max, lat_max, ncols, nrows)
        with rasterio.open(
            self._path, "w",
            driver="GTiff",
            height=nrows, width=ncols,
            count=1,
            dtype="float32",
            crs=CRS.from_epsg(4326),
            transform=transform,
            nodata=float("nan"),
            compress="deflate",
        ) as dst:
            dst.write(data.astype(np.float32), 1)


# ── Tab widget ────────────────────────────────────────────────────────────────

class TabExport(QWidget):

    def __init__(self, state, signals, parent=None):
        super().__init__(parent)
        self._state   = state
        self._signals = signals
        self._worker  = None
        self._build_ui()
        signals.pc_ready.connect(self._on_pc_ready)
        signals.grid_ready.connect(self._on_grid_ready)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(16)

        # ── XYZ export ──
        grp_xyz = QGroupBox("Export XYZ ASCII  (lon lat depth_m)")
        vx = QVBoxLayout(grp_xyz)

        self._rb_xyz_pc   = QRadioButton("Da point cloud (tutti i beam georeferenziati)")
        self._rb_xyz_grid = QRadioButton("Da griglia (celle valide, una per riga)")
        self._rb_xyz_pc.setChecked(True)
        vx.addWidget(self._rb_xyz_pc)
        vx.addWidget(self._rb_xyz_grid)

        self._btn_xyz = QPushButton("↓  Esporta XYZ…")
        self._btn_xyz.setEnabled(False)
        self._btn_xyz.setMinimumHeight(36)
        self._btn_xyz.clicked.connect(self._on_export_xyz)
        vx.addWidget(self._btn_xyz)
        root.addWidget(grp_xyz)

        # ── GeoTIFF export ──
        grp_tif = QGroupBox("Export GeoTIFF  (EPSG:4326, float32, depth positive-down)")
        vt = QVBoxLayout(grp_tif)
        note = QLabel(
            "Richiede griglia calcolata (Tab 4).\n"
            "Formato: single-band float32, nodata=NaN, compressione deflate.\n"
            "Compatibile con QGIS, GDAL, rasterio, Qimera."
        )
        note.setWordWrap(True)
        note.setStyleSheet("font-size: 11px; color: #aaa;")
        vt.addWidget(note)
        self._btn_geotiff = QPushButton("↓  Esporta GeoTIFF…")
        self._btn_geotiff.setEnabled(False)
        self._btn_geotiff.setMinimumHeight(36)
        self._btn_geotiff.clicked.connect(self._on_export_geotiff)
        vt.addWidget(self._btn_geotiff)
        root.addWidget(grp_tif)

        # ── Status ──
        self._lbl_status = QLabel("")
        self._lbl_status.setStyleSheet("font-size: 11px; color: #aaa;")
        self._lbl_status.setWordWrap(True)
        root.addWidget(self._lbl_status)

        root.addStretch()

    # ── Slots ─────────────────────────────────────────────────────────────────

    def _on_pc_ready(self):
        self._btn_xyz.setEnabled(True)

    def _on_grid_ready(self):
        self._btn_xyz.setEnabled(True)
        self._btn_geotiff.setEnabled(True)
        self._rb_xyz_grid.setEnabled(True)

    def _on_export_xyz(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Esporta XYZ", "batimetria.xyz",
            "XYZ ASCII (*.xyz *.txt);;Tutti (*)"
        )
        if not path:
            return
        kind = "xyz_grid" if self._rb_xyz_grid.isChecked() and self._state.has_grid() else "xyz_pc"
        if kind == "xyz_pc" and not self._state.has_point_cloud():
            QMessageBox.warning(self, "Export XYZ",
                                "Nessun progetto analizzato.\n"
                                "Esegui prima «Processa → progetto» nel tab Config.")
            return
        self._run_export(kind, path)

    def _on_export_geotiff(self):
        if not self._state.has_grid():
            QMessageBox.warning(self, "Export GeoTIFF",
                                "Calcola prima la griglia nel Tab 4.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Esporta GeoTIFF", "batimetria.tif",
            "GeoTIFF (*.tif *.tiff);;Tutti (*)"
        )
        if not path:
            return
        self._run_export("geotiff", path)

    def _run_export(self, kind: str, path: str):
        self._lbl_status.setText("Esportazione in corso…")
        self._worker = _ExportWorker(kind, path, self._state)
        self._worker.done.connect(self._on_done)
        self._worker.error.connect(self._on_error)
        self._worker.start()

    def _on_done(self, path: str):
        name = os.path.basename(path)
        size = os.path.getsize(path) / 1e6
        self._lbl_status.setText(f"✓  Salvato: {name}  ({size:.1f} MB)")

    def _on_error(self, msg: str):
        self._lbl_status.setText(f"Errore: {msg}")
        QMessageBox.critical(self, "Errore export", msg)
