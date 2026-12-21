"""
Settings Dialog
Dialog window for application settings
"""

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QDialogButtonBox,
    QTabWidget, QWidget, QFormLayout, QComboBox, QDoubleSpinBox,
    QLabel, QGroupBox, QCheckBox, QScrollArea,
)
from PySide6.QtCore import Signal, QLocale


def _cmap_qt_gradient(cmap_name: str, n: int = 12) -> str:
    """Return a Qt QSS qlineargradient string (left→right) for the given matplotlib colormap."""
    try:
        import matplotlib as _mpl
        cmap = _mpl.colormaps[cmap_name]
        stops = []
        for i in range(n):
            r, g, b, _ = cmap(i / (n - 1))
            pos = i / (n - 1)
            stops.append(f"stop:{pos:.3f} rgb({int(r*255)},{int(g*255)},{int(b*255)})")
        return "qlineargradient(spread:pad, x1:0, y1:0, x2:1, y2:0, " + ", ".join(stops) + ")"
    except Exception:
        return ""

from .settings_panel import SettingsPanel
from .mission_settings_panel import MissionSettingsPanel
from src.core.settings_manager import SettingsManager
from src.core import theme_manager
from src.data.dtm_ipc_worker import DtmIPCWorker


class SettingsDialog(QDialog):
    """
    Settings dialog window.
    Wraps SettingsPanel in a modal dialog with OK/Cancel/Apply buttons.

    Signals:
        settingsApplied: Emitted when settings are applied
        droneTrailStyleChanged: Emitted when drone trail style changes (immediate update)
    """

    settingsApplied = Signal()
    droneTrailStyleChanged = Signal(str)  # Propagates from SettingsPanel
    trailOptionsChanged = Signal()        # Propagates trail appearance changes
    missionActivated = Signal(str)        # Propagates from MissionSettingsPanel (project_dir)
    projectConfigChanged = Signal(str)    # Project config edited (e.g. split size)

    def __init__(self, settings_manager: SettingsManager, parent=None):
        """
        Initialize settings dialog.

        Args:
            settings_manager: SettingsManager instance
            parent: Parent widget
        """
        super().__init__(parent)

        self.settings = settings_manager

        # Setup dialog
        self.setWindowTitle("Settings - SINAPS Map Viewer")
        self.resize(480, 900)

        # Create layout
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(10, 10, 10, 10)

        # Tab widget
        self.tab_widget = QTabWidget()

        # Tab 1 — general settings (existing panel)
        self.settings_panel = SettingsPanel(settings_manager)
        self.tab_widget.addTab(self.settings_panel, "Impostazioni")

        # Tab 2 — mission management
        self.mission_panel = MissionSettingsPanel(settings_manager)
        self.tab_widget.addTab(self.mission_panel, "Missioni")

        # Tab 3 — DTM / bathymetry visualization
        self.dtm_vis_panel = self._build_dtm_vis_panel()
        self.tab_widget.addTab(self.dtm_vis_panel, "DTM / Bathy")

        # Tab 4 — Appearance (theme)
        self.appearance_panel = self._build_appearance_panel()
        self.tab_widget.addTab(self.appearance_panel, "Aspetto")

        layout.addWidget(self.tab_widget)

        # Add button box
        self.button_box = QDialogButtonBox()
        self.button_box.setStandardButtons(
            QDialogButtonBox.Ok |
            QDialogButtonBox.Cancel |
            QDialogButtonBox.Apply |
            QDialogButtonBox.Reset
        )

        layout.addWidget(self.button_box)

        # Connect buttons
        self.button_box.accepted.connect(self.on_ok)
        self.button_box.rejected.connect(self.on_cancel)
        self.button_box.button(QDialogButtonBox.Apply).clicked.connect(self.on_apply)
        self.button_box.button(QDialogButtonBox.Reset).clicked.connect(self.on_reset)

        # Connect settings panel signals
        self.settings_panel.settingsChanged.connect(self.on_settings_changed)
        self.settings_panel.droneTrailStyleChanged.connect(self.droneTrailStyleChanged)
        self.settings_panel.trailOptionsChanged.connect(self.trailOptionsChanged)

        # Propagate mission activation
        self.mission_panel.missionActivated.connect(self.missionActivated)
        self.mission_panel.projectConfigChanged.connect(self.projectConfigChanged)

        print("[SettingsDialog] Initialized")

    # ── DTM / Bathy visualization panel ──────────────────────────────────────

    def _build_dtm_vis_panel(self) -> QWidget:
        """Build the DTM / Bathymetry visualization settings tab."""
        panel = QWidget()
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(10)

        # ── Colormap ─────────────────────────────────────────────────────────
        grp_cmap = QGroupBox("Colormap (DTM live + Ortomosaico)")
        form_cmap = QFormLayout(grp_cmap)

        self._cmap_combo = QComboBox()
        self._cmap_combo.setFixedWidth(150)
        for label, name in DtmIPCWorker.AVAILABLE_COLORMAPS:
            self._cmap_combo.addItem(label, userData=name)
        self._cmap_combo.currentIndexChanged.connect(self._update_cmap_preview)

        self._cmap_preview = QLabel()
        self._cmap_preview.setMinimumHeight(20)
        self._cmap_preview.setMinimumWidth(80)
        self._cmap_preview.setStyleSheet("border-radius: 3px; border: 1px solid #666;")

        cmap_row_widget = QWidget()
        cmap_row = QHBoxLayout(cmap_row_widget)
        cmap_row.setContentsMargins(0, 0, 0, 0)
        cmap_row.setSpacing(8)
        cmap_row.addWidget(self._cmap_combo)
        cmap_row.addWidget(self._cmap_preview, 1)
        form_cmap.addRow("Colormap:", cmap_row_widget)

        outer.addWidget(grp_cmap)

        # ── DTM resolution ────────────────────────────────────────────────────
        grp_res = QGroupBox("Risoluzione griglia DTM")
        form_res = QFormLayout(grp_res)
        form_res.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)

        res_note = QLabel(
            "Dimensione cella in metri. Valori più bassi = più dettaglio,\n"
            "ma griglia più grande su survey estesi.\n"
            "Modifica effettiva al prossimo avvio del surveydriver."
        )
        res_note.setStyleSheet("QLabel { color: #888; font-size: 11px; }")
        res_note.setWordWrap(True)
        form_res.addRow(res_note)

        self._dtm_res_combo = QComboBox()
        self._dtm_res_combo.setFixedWidth(200)
        self._dtm_res_combo.addItem("0.5 m  (grossolana, USBL)", userData=0.5)
        self._dtm_res_combo.addItem("0.25 m (media)", userData=0.25)
        self._dtm_res_combo.addItem("0.1 m  (fine, raccomandato)", userData=0.1)
        self._dtm_res_combo.addItem("0.05 m (ultra-fine, <50×50 m)", userData=0.05)
        form_res.addRow("Risoluzione:", self._dtm_res_combo)

        outer.addWidget(grp_res)

        # ── Depth range ───────────────────────────────────────────────────────
        grp_range = QGroupBox("Scala profondità (normalizzazione colormap)")
        form_range = QFormLayout(grp_range)
        form_range.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)

        note = QLabel(
            "Valori sempre in metri positivi: 0 = superficie, valori più grandi = più in profondità.\n"
            "Lasciare su 'Auto' per adattarsi automaticamente ai dati."
        )
        note.setStyleSheet("QLabel { color: #888; font-size: 11px; }")
        note.setWordWrap(True)
        form_range.addRow(note)

        self._depth_auto_check = QCheckBox("Auto (min/max dai dati)")
        self._depth_auto_check.toggled.connect(self._on_depth_auto_toggled)
        form_range.addRow(self._depth_auto_check)

        _en = QLocale(QLocale.English, QLocale.UnitedStates)

        self._depth_vmin = QDoubleSpinBox()
        self._depth_vmin.setRange(0.0, 500.0)
        self._depth_vmin.setDecimals(1)
        self._depth_vmin.setSingleStep(0.5)
        self._depth_vmin.setSuffix(" m")
        self._depth_vmin.setValue(0.0)
        self._depth_vmin.setLocale(_en)
        self._depth_vmin.setFixedWidth(100)
        form_range.addRow("Minimo (superficie):", self._depth_vmin)

        self._depth_vmax = QDoubleSpinBox()
        self._depth_vmax.setRange(0.0, 500.0)
        self._depth_vmax.setDecimals(1)
        self._depth_vmax.setSingleStep(0.5)
        self._depth_vmax.setSuffix(" m")
        self._depth_vmax.setValue(5.0)
        self._depth_vmax.setLocale(_en)
        self._depth_vmax.setFixedWidth(100)
        form_range.addRow("Massimo (profondità):", self._depth_vmax)

        outer.addWidget(grp_range)
        outer.addStretch()

        return panel

    # ── Appearance panel ─────────────────────────────────────────────────────

    def _build_appearance_panel(self) -> QWidget:
        """Build the Appearance settings tab (theme + trail style)."""
        # Inner widget with all content
        inner = QWidget()
        outer = QVBoxLayout(inner)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(10)

        grp = QGroupBox("Tema dell'interfaccia")
        form = QFormLayout(grp)

        self._theme_combo = QComboBox()
        self._theme_combo.addItem("Scuro (Dark)",  userData="dark")
        self._theme_combo.addItem("Chiaro (Light)", userData="light")
        form.addRow("Tema:", self._theme_combo)

        note = QLabel("Il tema viene applicato immediatamente dopo aver cliccato Applica / OK.")
        note.setStyleSheet("QLabel { font-size: 11px; }")
        note.setWordWrap(True)
        form.addRow(note)

        outer.addWidget(grp)

        # Trail style section (moved from Impostazioni tab)
        outer.addWidget(self.settings_panel.trail_options_widget)
        outer.addStretch()

        # Wrap in scroll area so it works at any dialog height
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(inner)
        return scroll

    def _load_appearance_to_ui(self) -> None:
        name = self.settings.get("display", "theme", default="dark")
        for i in range(self._theme_combo.count()):
            if self._theme_combo.itemData(i) == name:
                self._theme_combo.setCurrentIndex(i)
                break

    def _save_appearance_from_ui(self) -> None:
        self.settings.set("display", "theme", value=self._theme_combo.currentData())

    def _on_depth_auto_toggled(self, checked: bool) -> None:
        self._depth_vmin.setEnabled(not checked)
        self._depth_vmax.setEnabled(not checked)

    def _update_cmap_preview(self) -> None:
        """Update the colormap gradient preview label."""
        name = self._cmap_combo.currentData()
        grad = _cmap_qt_gradient(name) if name else ""
        if grad:
            self._cmap_preview.setStyleSheet(
                f"QLabel {{ background: {grad}; border-radius: 3px; border: 1px solid #666; }}"
            )
        else:
            self._cmap_preview.setStyleSheet(
                "QLabel { background: #888888; border-radius: 3px; border: 1px solid #666; }"
            )

    def _load_dtm_vis_to_ui(self) -> None:
        """Load DTM/Bathy settings from SettingsManager into the vis panel."""
        cmap_name = self.settings.get("dtm_vis", "colormap", default="jet_r")
        for i in range(self._cmap_combo.count()):
            if self._cmap_combo.itemData(i) == cmap_name:
                self._cmap_combo.setCurrentIndex(i)
                break
        self._update_cmap_preview()

        res = float(self.settings.get("dtm_vis", "resolution_m", default=0.1))
        best = 0
        best_dist = float('inf')
        for i in range(self._dtm_res_combo.count()):
            d = abs(self._dtm_res_combo.itemData(i) - res)
            if d < best_dist:
                best_dist, best = d, i
        self._dtm_res_combo.setCurrentIndex(best)

        auto = self.settings.get("dtm_vis", "depth_auto", default=True)
        self._depth_auto_check.setChecked(bool(auto))
        self._depth_vmin.setValue(float(self.settings.get("dtm_vis", "depth_vmin", default=0.0)))
        self._depth_vmax.setValue(float(self.settings.get("dtm_vis", "depth_vmax", default=5.0)))
        self._on_depth_auto_toggled(bool(auto))

    def _save_dtm_vis_from_ui(self) -> None:
        """Save DTM/Bathy settings from vis panel into SettingsManager."""
        self.settings.set("dtm_vis", "colormap",     value=self._cmap_combo.currentData())
        self.settings.set("dtm_vis", "resolution_m", value=self._dtm_res_combo.currentData())
        self.settings.set("dtm_vis", "depth_auto",   value=self._depth_auto_check.isChecked())
        self.settings.set("dtm_vis", "depth_vmin",   value=self._depth_vmin.value())
        self.settings.set("dtm_vis", "depth_vmax",   value=self._depth_vmax.value())

    def on_ok(self):
        """Handle OK button - Apply and close"""
        print("[SettingsDialog] OK clicked")

        # Save settings
        self.settings_panel.save_settings_from_ui()
        self._save_dtm_vis_from_ui()
        self._save_appearance_from_ui()
        self.settings.save_settings()

        # Emit signal
        self.settingsApplied.emit()

        # Accept dialog
        self.accept()

    def on_cancel(self):
        """Handle Cancel button - Close without saving"""
        print("[SettingsDialog] Cancel clicked")

        # Reload original settings (discard changes)
        self.settings_panel.load_settings_to_ui()

        # Reject dialog
        self.reject()

    def on_apply(self):
        """Handle Apply button - Save without closing"""
        print("[SettingsDialog] Apply clicked")

        # Save settings
        self.settings_panel.save_settings_from_ui()
        self._save_dtm_vis_from_ui()
        self._save_appearance_from_ui()
        self.settings.save_settings()

        # Emit signal
        self.settingsApplied.emit()

    def on_reset(self):
        """Handle Reset button — restore defaults and reload UI."""
        self.settings_panel.on_reset_defaults()

    def on_settings_changed(self):
        """Handle settings changed from panel"""
        # Settings were saved by the panel itself
        self.settingsApplied.emit()

    def showEvent(self, event):
        """Called when dialog is shown"""
        self.settings_panel.load_settings_to_ui()
        self.mission_panel.load_from_settings()
        self._load_dtm_vis_to_ui()
        self._load_appearance_to_ui()
        super().showEvent(event)


# =============================================================================
# STANDALONE TEST
# =============================================================================

if __name__ == "__main__":
    import sys
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)

    # Create settings manager
    settings = SettingsManager("config/config.json")

    # Create and show settings dialog
    dialog = SettingsDialog(settings)

    if dialog.exec():
        print("Dialog accepted (OK clicked)")
    else:
        print("Dialog rejected (Cancel clicked)")

    sys.exit(0)
