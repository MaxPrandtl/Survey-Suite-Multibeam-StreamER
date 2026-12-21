"""
raw_inspector.py
Post-mission raw file inspector.

Primary class: RawInspectorWidget(QWidget) — embeddable in the Suite 3D tab.
Convenience wrapper: RawInspectorWindow(QMainWindow) — if standalone use is needed.

Scans a surveydriver .raw file and reports:
  - packet counts and rates by type
  - STDBIN navigation quality (blocks present, rate)
  - BTH0 geometry summary (beam count, sound speed)
  - synchronisation assessment between nav and sonar
  - diagnostic flags (STDBIN absent → HDF5 nav required, etc.)
"""

import os
import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QFileDialog, QTextEdit, QGroupBox, QSplitter, QSizePolicy,
    QProgressBar, QFrame, QMessageBox,
)
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont, QColor

# ── Raw file record header (little-endian) ────────────────────────────────────
#   [8B double rx_time][2B u16 port][2B u16 payload_len]
_HDR = struct.Struct('<dHH')
_HDR_SIZE = _HDR.size  # 12

# ── Port → (short_name, description) ─────────────────────────────────────────
PORT_INFO = {
    1886: ("STDBIN",  "Phins C3 Navigation"),
    4000: ("BTH0",    "Bathymetry"),
    4001: ("TPX0",    "TruePix Sidescan"),
    4002: ("STH0",    "Head Status"),
    4003: ("AID0",    "Acoustic Image"),
    4005: ("WCD0",    "Water Column"),
    4006: ("SNI0",    "Snippets"),
    9882: ("MQTT",    "Aux Sensors (alt/SVS/CT)"),
}


# ── Synthetic STDBIN V3 builder ───────────────────────────────────────────────
# Produces a minimal STDBIN V3 binary packet containing:
#   Nav bit 0 = AttitudeHeading (12B): heading, roll, pitch [f32 BE]
#   Nav bit 7 = Position       (21B): lat [f64], lon [f64], alt_ref [u8=0], alt [f32] BE
# Header layout (25B):
#   [0:2]  = 'IX'  (magic)
#   [2]    = 3     (protocol version)
#   [3:7]  = nav_mask       (u32 BE)
#   [7:11] = ext_nav_mask   (u32 BE)
#   [11:15]= ext_data_mask  (u32 BE)
#   [15:17]= tsize          (u16 BE) — total byte size of frame
#   [17:21]= validity_time  (u32 BE) — 0 (unavailable for synthetic frames)
#   [21:25]= counter        (u32 BE)

_STDBIN_HDR_FMT  = struct.Struct('>2sBIIIHII')   # 25 B
_STDBIN_ATT_FMT  = struct.Struct('>fff')           # 12 B
_STDBIN_POS_FMT  = struct.Struct('>ddBf')          # 21 B
_STDBIN_NAV_MASK = (1 << 0) | (1 << 7)            # AttitudeHeading + Position
_STDBIN_TSIZE    = 25 + 12 + 21                    # 58 B

_RAW_REC_FMT = struct.Struct('<dHH')               # tx_time, port, payload_len


def _build_stdbin_v3(heading_deg: float, roll_deg: float, pitch_deg: float,
                     lat_deg: float, lon_deg: float, alt_m: float,
                     counter: int) -> bytes:
    """Build a minimal synthetic STDBIN V3 packet (AttitudeHeading + Position)."""
    hdr = _STDBIN_HDR_FMT.pack(
        b'IX', 3,
        _STDBIN_NAV_MASK, 0, 0,
        _STDBIN_TSIZE, 0,
        counter & 0xFFFF_FFFF,
    )
    att = _STDBIN_ATT_FMT.pack(heading_deg, roll_deg, pitch_deg)
    pos = _STDBIN_POS_FMT.pack(lat_deg, lon_deg, 0, alt_m)
    return hdr + att + pos


# ── Stats containers ──────────────────────────────────────────────────────────

@dataclass
class PortStats:
    port: int
    count: int = 0
    first_ts: float = 0.0
    last_ts:  float = 0.0
    total_payload_bytes: int = 0
    # BTH0-specific
    bth0_n_points: int = 0
    bth0_sound_speed: float = 0.0
    # STDBIN-specific
    stdbin_has_attitude: bool = False
    stdbin_has_position: bool = False
    stdbin_has_speed:    bool = False
    stdbin_has_depth:    bool = False
    stdbin_has_dvl:      bool = False
    stdbin_nav_mask:     int  = 0
    stdbin_ext_mask:     int  = 0

    @property
    def duration_s(self) -> float:
        return max(0.0, self.last_ts - self.first_ts)

    @property
    def rate_hz(self) -> float:
        if self.duration_s > 0.1 and self.count > 1:
            return (self.count - 1) / self.duration_s
        return 0.0

    @property
    def avg_size_bytes(self) -> float:
        return self.total_payload_bytes / self.count if self.count else 0.0


@dataclass
class RawFileStats:
    path: str = ""
    file_size: int = 0
    total_packets: int = 0
    first_ts: float = 0.0
    last_ts:  float = 0.0
    parse_errors: int = 0
    ports: Dict[int, PortStats] = field(default_factory=dict)
    # Sync assessment
    sync_overlap_s: float = 0.0
    sync_max_nav_gap_s: float = 0.0
    sync_max_bth0_gap_s: float = 0.0
    sync_avg_nav_interval_ms: float = 0.0
    sync_avg_bth0_interval_ms: float = 0.0

    @property
    def duration_s(self) -> float:
        return max(0.0, self.last_ts - self.first_ts)


# ── Background scanner ────────────────────────────────────────────────────────

class RawScanWorker(QThread):
    progress = Signal(int)
    finished = Signal(object)   # RawFileStats

    def __init__(self, path: str, parent=None):
        super().__init__(parent)
        self._path = path

    def run(self):
        stats = RawFileStats(path=self._path)
        try:
            stats.file_size = os.path.getsize(self._path)
        except OSError:
            self.finished.emit(stats)
            return

        stdbin_ts: List[float] = []
        bth0_ts:   List[float] = []

        BTH0_MAGIC   = b'BTH0'
        BTH0_MIN_LEN = 128
        STDBIN_I     = ord('I')
        STDBIN_X     = ord('X')

        try:
            with open(self._path, 'rb') as f:
                bytes_read = 0
                last_prog  = -1

                while True:
                    hdr_bytes = f.read(_HDR_SIZE)
                    if len(hdr_bytes) < _HDR_SIZE:
                        break

                    rx_time, port, payload_len = _HDR.unpack(hdr_bytes)
                    payload = f.read(payload_len)
                    if len(payload) < payload_len:
                        stats.parse_errors += 1
                        break

                    bytes_read += _HDR_SIZE + payload_len

                    ps = stats.ports.get(port)
                    if ps is None:
                        ps = PortStats(port=port, first_ts=rx_time)
                        stats.ports[port] = ps
                    ps.count += 1
                    ps.last_ts = rx_time
                    ps.total_payload_bytes += payload_len

                    if stats.total_packets == 0:
                        stats.first_ts = rx_time
                    stats.last_ts = rx_time
                    stats.total_packets += 1

                    # BTH0 quick-parse (first valid ping only)
                    if port == 4000 and ps.bth0_n_points == 0 \
                            and len(payload) >= BTH0_MIN_LEN \
                            and payload[:4] == BTH0_MAGIC:
                        h0d = payload[16:]
                        if len(h0d) >= 112:
                            sv  = struct.unpack('>f', h0d[40:44])[0]
                            np_ = struct.unpack('>H', h0d[110:112])[0]
                            ps.bth0_sound_speed = sv
                            ps.bth0_n_points    = np_

                    # STDBIN quick-parse (first valid frame only)
                    if port == 1886 and not ps.stdbin_has_attitude \
                            and len(payload) >= 25 \
                            and payload[0] == STDBIN_I \
                            and payload[1] == STDBIN_X \
                            and payload[2] == 3:
                        nav_mask = struct.unpack('>I', payload[3:7])[0]
                        ext_mask = struct.unpack('>I', payload[7:11])[0]
                        ps.stdbin_nav_mask = nav_mask
                        ps.stdbin_ext_mask = ext_mask
                        ps.stdbin_has_attitude = bool(nav_mask & (1 << 0))
                        ps.stdbin_has_position = bool(nav_mask & (1 << 7))
                        ps.stdbin_has_speed    = bool(nav_mask & (1 << 9))
                        ps.stdbin_has_depth    = bool(ext_mask & (1 << 9))
                        ps.stdbin_has_dvl      = bool(ext_mask & (1 << 10))

                    # Collect sampled timestamps for sync analysis
                    if port == 1886 and stats.total_packets % 10 == 0:
                        stdbin_ts.append(rx_time)
                    if port == 4000 and stats.total_packets % 10 == 0:
                        bth0_ts.append(rx_time)

                    prog = int(100 * bytes_read / max(1, stats.file_size))
                    if prog != last_prog:
                        self.progress.emit(prog)
                        last_prog = prog

        except Exception:
            stats.parse_errors += 1

        _compute_sync(stats, stdbin_ts, bth0_ts)
        self.progress.emit(100)
        self.finished.emit(stats)


def _compute_sync(stats: RawFileStats,
                  stdbin_ts: List[float], bth0_ts: List[float]):
    nav = stats.ports.get(1886)
    bth = stats.ports.get(4000)
    if not nav or not bth:
        return
    overlap_start = max(nav.first_ts, bth.first_ts)
    overlap_end   = min(nav.last_ts,  bth.last_ts)
    stats.sync_overlap_s = max(0.0, overlap_end - overlap_start)

    def _avg_interval_ms(ts_list):
        if len(ts_list) < 2:
            return 0.0
        diffs = [ts_list[i+1] - ts_list[i] for i in range(len(ts_list)-1)
                 if ts_list[i+1] > ts_list[i]]
        return (sum(diffs) / len(diffs) * 1000) if diffs else 0.0

    def _max_gap_s(ts_list):
        if len(ts_list) < 2:
            return 0.0
        return max(ts_list[i+1] - ts_list[i] for i in range(len(ts_list)-1))

    # Sampled at every 10th packet → divide by 10 for actual interval
    stats.sync_avg_nav_interval_ms  = _avg_interval_ms(stdbin_ts) / 10.0
    stats.sync_avg_bth0_interval_ms = _avg_interval_ms(bth0_ts)   / 10.0
    stats.sync_max_nav_gap_s  = _max_gap_s(stdbin_ts)
    stats.sync_max_bth0_gap_s = _max_gap_s(bth0_ts)


# ── Inspector widget (embeddable in Suite 3D tab) ────────────────────────────

class RawInspectorWidget(QWidget):
    """
    Embeddable widget for inspecting a .raw mission file.
    Provides packet statistics, diagnostics, and sync quality assessment.
    Used as a tab in ProcessingSuiteWindow.
    """

    # Emitted when the user clicks "Processa →" after a successful scan.
    # Payload: path to the verified .raw file.
    process_raw_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._worker: Optional[RawScanWorker] = None
        self._build_ui()

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setSpacing(8)
        root.setContentsMargins(10, 10, 10, 10)

        # Top bar
        top = QHBoxLayout()
        self._lbl_file = QLabel("Nessun file caricato")
        self._lbl_file.setWordWrap(True)
        top.addWidget(self._lbl_file, 1)
        btn_open = QPushButton("Apri .raw…")
        btn_open.setFixedWidth(110)
        btn_open.clicked.connect(self._open_file)
        top.addWidget(btn_open)
        self._btn_process = QPushButton("Processa →")
        self._btn_process.setFixedWidth(110)
        self._btn_process.setEnabled(False)
        self._btn_process.setToolTip(
            "Invia questo raw file alla Suite 3D per georef + gridding.\n"
            "Richiede STDBIN (nav) e BTH0 (sonar) entrambi presenti."
        )
        self._btn_process.clicked.connect(self._on_processa)
        top.addWidget(self._btn_process)
        root.addLayout(top)

        self._progress = QProgressBar()
        self._progress.setVisible(False)
        root.addWidget(self._progress)

        self._lbl_summary = QLabel("")
        self._lbl_summary.setWordWrap(True)
        root.addWidget(self._lbl_summary)

        # Import nav banner (shown only when STDBIN absent)
        self._import_row = QWidget()
        import_layout = QHBoxLayout(self._import_row)
        import_layout.setContentsMargins(0, 0, 0, 0)
        self._import_lbl = QLabel(
            "⚠️  STDBIN assente — i dati di navigazione non sono nel raw file."
        )
        self._import_lbl.setStyleSheet("color: #e0a000; font-size: 11px;")
        import_layout.addWidget(self._import_lbl, 1)
        self._btn_import_nav = QPushButton("Importa nav da HDF5 →")
        self._btn_import_nav.setFixedWidth(185)
        self._btn_import_nav.setToolTip(
            "Legge /navigation dall'HDF5 e appende frame STDBIN sintetici al .raw,\n"
            "rendendolo autosufficiente per la re-analisi futura."
        )
        self._btn_import_nav.clicked.connect(self._import_nav_from_hdf5)
        import_layout.addWidget(self._btn_import_nav)
        self._import_row.setVisible(False)
        root.addWidget(self._import_row)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        root.addWidget(sep)

        # Packet type table
        grp_table = QGroupBox("Pacchetti per tipo")
        vt = QVBoxLayout(grp_table)
        self._table = QTableWidget(0, 7)
        self._table.setHorizontalHeaderLabels([
            "Tipo", "Porta", "Pacchetti", "Rate (Hz)", "Durata (s)",
            "Dim media (B)", "Dettagli"
        ])
        self._table.horizontalHeader().setSectionResizeMode(
            6, QHeaderView.ResizeMode.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        vt.addWidget(self._table)
        root.addWidget(grp_table, 3)

        # Diagnostics + sync side by side
        splitter = QSplitter(Qt.Orientation.Horizontal)

        grp_diag = QGroupBox("Diagnostica")
        vd = QVBoxLayout(grp_diag)
        self._txt_diag = QTextEdit()
        self._txt_diag.setReadOnly(True)
        self._txt_diag.setFont(QFont("Courier New", 9))
        vd.addWidget(self._txt_diag)
        splitter.addWidget(grp_diag)

        grp_sync = QGroupBox("Sincronizzazione")
        vs = QVBoxLayout(grp_sync)
        self._txt_sync = QTextEdit()
        self._txt_sync.setReadOnly(True)
        self._txt_sync.setFont(QFont("Courier New", 9))
        vs.addWidget(self._txt_sync)
        splitter.addWidget(grp_sync)

        splitter.setSizes([400, 380])
        root.addWidget(splitter, 2)

    # ── File open ─────────────────────────────────────────────────────────────

    def _open_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Apri raw file", "", "Raw files (*.raw);;All files (*)"
        )
        if path:
            self.load_file(path)

    def load_file(self, path: str):
        """Load and scan a .raw file (can be called externally)."""
        if self._worker and self._worker.isRunning():
            self._worker.quit()

        self._current_raw_path = path
        self._import_row.setVisible(False)

        self._lbl_file.setText(f"Scansione: {path}")
        self._progress.setValue(0)
        self._progress.setVisible(True)
        self._table.setRowCount(0)
        self._txt_diag.clear()
        self._txt_sync.clear()

        self._btn_process.setEnabled(False)
        self._worker = RawScanWorker(path, self)
        self._worker.progress.connect(self._progress.setValue)
        self._worker.finished.connect(self._on_scan_done)
        self._worker.start()

    # ── Scan complete ─────────────────────────────────────────────────────────

    def _on_scan_done(self, stats: RawFileStats):
        self._progress.setVisible(False)
        # Show import banner only when STDBIN is absent
        stdbin_absent = 1886 not in stats.ports
        self._import_row.setVisible(stdbin_absent and hasattr(self, '_current_raw_path'))
        # Enable "Processa →" only when both STDBIN nav and BTH0 sonar are present
        ready = (1886 in stats.ports) and (4000 in stats.ports)
        self._btn_process.setEnabled(ready)
        size_mb = stats.file_size / 1_048_576
        self._lbl_file.setText(os.path.basename(stats.path))
        self._lbl_summary.setText(
            f"Dimensione: {size_mb:.1f} MB  |  "
            f"Durata: {stats.duration_s:.1f} s  |  "
            f"Pacchetti totali: {stats.total_packets:,}  |  "
            f"Errori parse: {stats.parse_errors}"
        )
        self._populate_table(stats)
        self._populate_diagnostics(stats)
        self._populate_sync(stats)

    # ── Table ─────────────────────────────────────────────────────────────────

    def _populate_table(self, stats: RawFileStats):
        ports_sorted = sorted(stats.ports.keys())
        self._table.setRowCount(len(ports_sorted))

        for row, port in enumerate(ports_sorted):
            ps = stats.ports[port]
            short, desc = PORT_INFO.get(port, (f"PORT_{port}", "Unknown"))

            self._table.setItem(row, 0, _cell(f"{short} — {desc}"))
            self._table.setItem(row, 1, _cell(str(port)))
            self._table.setItem(row, 2, _cell(f"{ps.count:,}"))
            self._table.setItem(row, 3, _cell(f"{ps.rate_hz:.1f}"))
            self._table.setItem(row, 4, _cell(f"{ps.duration_s:.1f}"))
            self._table.setItem(row, 5, _cell(f"{ps.avg_size_bytes:.0f}"))
            self._table.setItem(row, 6, _cell(_port_detail(ps)))

            # Colour-code critical types
            if port in (1886, 4000):
                color = QColor("#1e4d1e") if ps.count > 0 else QColor("#4d1e1e")
                for col in range(7):
                    item = self._table.item(row, col)
                    if item:
                        item.setBackground(color)

    # ── Diagnostics ───────────────────────────────────────────────────────────

    def _populate_diagnostics(self, stats: RawFileStats):
        lines = []

        def ok(msg):   lines.append(f"✅  {msg}")
        def warn(msg): lines.append(f"⚠️  {msg}")
        def err(msg):  lines.append(f"❌  {msg}")

        nav = stats.ports.get(1886)
        if nav:
            ok(f"STDBIN Phins C3: {nav.count:,} frame  ({nav.rate_hz:.1f} Hz)")
            if nav.stdbin_has_position:
                ok("  ├ Posizione (lat/lon): presente")
            else:
                err("  ├ Posizione (lat/lon): ASSENTE — impossibile georeference")
            if nav.stdbin_has_attitude:
                ok("  ├ Assetto (hdg/roll/pitch): presente")
            else:
                warn("  ├ Assetto: assente")
            if nav.stdbin_has_depth:
                ok("  ├ Profondità DVL: presente")
            else:
                warn("  ├ Profondità DVL: assente")
            if nav.stdbin_has_dvl:
                ok("  └ DVL ground speed: presente")
        else:
            err("STDBIN Phins C3: ASSENTE nel raw file")
            warn("  → Per georeference usare /navigation dall'HDF5")

        lines.append("")

        bth = stats.ports.get(4000)
        if bth:
            ok(f"BTH0 Bathymetry: {bth.count:,} ping  ({bth.rate_hz:.1f} Hz)")
            if bth.bth0_n_points:
                ok(f"  ├ Beam per ping: {bth.bth0_n_points}")
                ok(f"  └ Sound speed (primo ping): {bth.bth0_sound_speed:.1f} m/s")
        else:
            err("BTH0 Bathymetry: ASSENTE")

        lines.append("")

        for port, (short, desc) in PORT_INFO.items():
            if port in (1886, 4000):
                continue
            ps = stats.ports.get(port)
            if ps:
                ok(f"{short} ({desc}): {ps.count:,} ({ps.rate_hz:.1f} Hz)")
            elif port in (4001, 4002):
                warn(f"{short} ({desc}): assente")

        if stats.parse_errors:
            lines.append("")
            warn(f"Errori di parsing: {stats.parse_errors} (file troncato o corrotto?)")

        self._txt_diag.setPlainText("\n".join(lines))

    # ── Sync assessment ───────────────────────────────────────────────────────

    def _populate_sync(self, stats: RawFileStats):
        nav = stats.ports.get(1886)
        bth = stats.ports.get(4000)
        lines = []

        if not nav or not bth:
            lines.append("Dati insufficienti per analisi sync.")
            lines.append("Servono sia STDBIN (porta 1886) che BTH0 (porta 4000).")
            self._txt_sync.setPlainText("\n".join(lines))
            return

        lines.append("── Intervalli medi ──")
        nav_i  = stats.sync_avg_nav_interval_ms
        bth_i  = stats.sync_avg_bth0_interval_ms
        lines.append(f"Nav  (STDBIN): {nav_i:.1f} ms  "
                     f"→  {1000/max(1,nav_i):.1f} Hz")
        lines.append(f"Sonar (BTH0):  {bth_i:.1f} ms  "
                     f"→  {1000/max(1,bth_i):.1f} Hz")
        lines.append("")

        lines.append("── Gap massimi ──")
        lines.append(f"Nav max gap:   {stats.sync_max_nav_gap_s*1000:.0f} ms")
        lines.append(f"Sonar max gap: {stats.sync_max_bth0_gap_s*1000:.0f} ms")
        lines.append("")

        lines.append("── Sovrapposizione temporale ──")
        lines.append(f"Nav:   {nav.first_ts:.1f} → {nav.last_ts:.1f}  "
                     f"({nav.duration_s:.1f} s)")
        lines.append(f"Sonar: {bth.first_ts:.1f} → {bth.last_ts:.1f}  "
                     f"({bth.duration_s:.1f} s)")
        lines.append(f"Overlap: {stats.sync_overlap_s:.1f} s")
        if stats.sync_overlap_s < 5.0:
            lines.append("⚠️  Overlap ridotto — verificare sequenza avvio")
        lines.append("")

        lines.append("── Stima errore georef (interpolazione) ──")
        if nav_i > 0:
            # At 2 knots (1.03 m/s): max pos error = v × half_nav_interval
            err_cm = 1.03 * (nav_i / 2000.0) * 100
            lines.append(f"Nav interval: {nav_i:.1f} ms")
            lines.append(f"Errore max @ 2 kn: ~{err_cm:.1f} cm")
            if err_cm < 3:
                lines.append("✅  Sincronizzazione eccellente")
            elif err_cm < 10:
                lines.append("✅  Sincronizzazione buona")
            else:
                lines.append("⚠️  Nav rate basso — considera Output B a freq. maggiore")

        lines.append("")
        lines.append("── Metodo di sync ──")
        lines.append("Entrambi i flussi sono stampati con rx_time del laptop")
        lines.append("(stesso processo, stesso clock). Jitter atteso: < 1 ms.")
        lines.append("Georeference: interpolazione lineare nav sul timestamp ping.")

        self._txt_sync.setPlainText("\n".join(lines))

    # ── Process raw ───────────────────────────────────────────────────────────

    def _on_processa(self):
        """Emit process_raw_requested so the Suite 3D can start processing."""
        if hasattr(self, '_current_raw_path'):
            self.process_raw_requested.emit(self._current_raw_path)

    # ── Nav import from HDF5 ──────────────────────────────────────────────────

    def _import_nav_from_hdf5(self):
        """
        Read /navigation from an HDF5 mission file and produce a NEW .raw file
        that is a byte-identical copy of the original plus synthetic STDBIN V3
        records appended at the end.  The original file is never modified.
        """
        if not hasattr(self, '_current_raw_path'):
            return

        # ── 1. Choose HDF5 source ─────────────────────────────────────────────
        h5_path, _ = QFileDialog.getOpenFileName(
            self, "Seleziona HDF5 missione con navigazione",
            os.path.dirname(self._current_raw_path),
            "HDF5 files (*.h5 *.hdf5);;All files (*)"
        )
        if not h5_path:
            return

        # ── 2. Choose output path ─────────────────────────────────────────────
        base, ext = os.path.splitext(self._current_raw_path)
        suggested = base + "_nav" + ext
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Salva raw con navigazione come…",
            suggested,
            "Raw files (*.raw);;All files (*)"
        )
        if not out_path:
            return

        # ── 3. Load nav from HDF5 ─────────────────────────────────────────────
        try:
            import h5py
            import numpy as np
        except ImportError as e:
            QMessageBox.critical(self, "Dipendenza mancante",
                                 f"h5py / numpy non installati: {e}")
            return

        try:
            with h5py.File(h5_path, 'r') as f:
                nav        = f['/navigation']
                timestamps = nav['timestamps'][:]
                lats       = nav['latitude'][:]
                lons       = nav['longitude'][:]
                headings   = nav['heading_deg'][:]
                rolls      = nav['roll_deg'][:]
                pitches    = nav['pitch_deg'][:]
                alts = nav['altitude_m'][:] if 'altitude_m' in nav \
                       else np.zeros(len(timestamps), dtype=np.float32)
        except Exception as e:
            QMessageBox.critical(self, "Errore lettura HDF5", str(e))
            return

        n = len(timestamps)
        if n == 0:
            QMessageBox.warning(self, "Dati vuoti",
                                "Il gruppo /navigation nell'HDF5 è vuoto.")
            return

        # ── 4. Stream-copy original + append synthetic STDBIN ────────────────
        self._progress.setVisible(True)
        self._progress.setValue(0)
        _CHUNK = 4 * 1024 * 1024  # 4 MB chunks

        try:
            src_size = os.path.getsize(self._current_raw_path)
            written  = 0

            with open(self._current_raw_path, 'rb') as src, \
                 open(out_path, 'wb') as dst:

                # Copy original byte-for-byte
                while True:
                    chunk = src.read(_CHUNK)
                    if not chunk:
                        break
                    dst.write(chunk)
                    written += len(chunk)
                    self._progress.setValue(
                        int(50 * written / max(1, src_size)))

                # Append synthetic STDBIN records
                for i in range(n):
                    pkt = _build_stdbin_v3(
                        float(headings[i]), float(rolls[i]), float(pitches[i]),
                        float(lats[i]),     float(lons[i]),  float(alts[i]),
                        counter=i,
                    )
                    dst.write(_RAW_REC_FMT.pack(float(timestamps[i]), 1886, len(pkt)))
                    dst.write(pkt)
                    if i % 500 == 0:
                        self._progress.setValue(50 + int(50 * i / n))

        except Exception as e:
            self._progress.setVisible(False)
            QMessageBox.critical(self, "Errore scrittura", str(e))
            return

        self._progress.setVisible(False)

        out_mb = os.path.getsize(out_path) / 1_048_576
        QMessageBox.information(
            self, "Completato",
            f"File creato ({out_mb:.1f} MB):\n{os.path.basename(out_path)}\n\n"
            f"Aggiunti {n:,} frame STDBIN sintetici.\n"
            f"Sorgente nav: {os.path.basename(h5_path)}\n"
            f"Originale intatto: {os.path.basename(self._current_raw_path)}"
        )

        # Open the new file in the inspector
        self.load_file(out_path)


# ── Standalone window wrapper ─────────────────────────────────────────────────

class RawInspectorWindow(QMainWindow):
    """Thin QMainWindow wrapper around RawInspectorWidget for standalone use."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Inspector — Raw File")
        self.resize(820, 680)
        self._widget = RawInspectorWidget(self)
        self.setCentralWidget(self._widget)

    def load_file(self, path: str):
        self._widget.load_file(path)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _cell(text: str) -> QTableWidgetItem:
    item = QTableWidgetItem(str(text))
    item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
    return item


def _port_detail(ps: PortStats) -> str:
    if ps.port == 4000:
        if ps.bth0_n_points:
            return f"{ps.bth0_n_points} beam/ping, sv={ps.bth0_sound_speed:.1f} m/s"
        return "BTH0 magic non trovato nei primi pacchetti"
    if ps.port == 1886:
        flags = []
        if ps.stdbin_has_attitude: flags.append("Att")
        if ps.stdbin_has_position: flags.append("Pos")
        if ps.stdbin_has_speed:    flags.append("Vel")
        if ps.stdbin_has_depth:    flags.append("Depth")
        if ps.stdbin_has_dvl:      flags.append("DVL")
        return "Blocchi: " + ", ".join(flags) if flags else "nessun blocco nav trovato"
    return ""
