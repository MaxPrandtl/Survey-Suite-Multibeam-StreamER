"""
Main Window
Main application window integrating all components
"""

from PySide6.QtWidgets import QMainWindow, QMessageBox, QLabel, QFileDialog, QSlider, QWidgetAction, QWidget, QHBoxLayout, QFrame, QVBoxLayout, QGroupBox, QPushButton, QToolBar, QApplication, QSizePolicy, QComboBox
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QAction
import time
import math
import os
import subprocess
import sys

from .main_window_ui import Ui_MainWindow
from src.map.geotiff_tile_server import GeoTiffTileServer, HAS_RASTERIO
from .settings_dialog import SettingsDialog
from .map_viewer import MapViewer
from .sensor_led import SensorLED
from .pin_dialog import PinDialog
from .pins_manager_dialog import PinsManagerDialog
from src.core.settings_manager import SettingsManager
from src.core import theme_manager
from src.data.database_worker import DatabaseWorker
from src.data.database_config import DatabaseConfig
from src.data.websocket_worker import WebSocketWorker
from src.data.mqtt_worker import MQTTWorker
from src.data.stdbin_ipc_worker import StdbinIPCWorker
from src.data.bathy_ipc_worker import BathyIPCWorker
from src.data.pins_manager import PinsManager
from src.data.coordinate_converter import CoordinateConverter
from src.data.mission_manager import MissionManager, LeverArms
from src.data.recording_controller import RecordingController
from src.gui.new_mission_dialog import NewMissionDialog
from src.gui.ping_fan_window import PingFanWindow
from src.gui.sidescan_window import SidescanWindow
from src.gui.acoustic_window import AcousticImageWindow
from src.data.truepix_ipc_worker import TruePixIPCWorker
from src.data.acoustic_ipc_worker import AcousticIPCWorker
from src.data.dtm_ipc_worker import DtmIPCWorker
# ProcessingSuite is launched as a detached process — no import needed at runtime


class MainWindow(QMainWindow):
    """
    Main application window.

    Components:
    - Map Viewer (fullscreen)
    - Menu bar
    - Toolbar
    - Status bar
    - Settings Dialog (accessible via menu/toolbar)
    """

    def __init__(self, settings_manager: SettingsManager):
        """
        Initialize main window.

        Args:
            settings_manager: SettingsManager instance
        """
        super().__init__()

        # Store settings manager
        self.settings = settings_manager

        # Database worker and config
        self.db_worker = None
        self.db_config = None
        self.mission_settings = None  # Mission settings (vessel/drone configs)

        # WebSocket worker for live mode
        self.websocket_worker = None

        # surveydriver subprocess (launched automatically on startup)
        self._surveydriver_proc = None

        # MQTT worker for auxiliary sensors (pa200, miniSVS, miniCT)
        self.mqtt_worker = None

        # STDBIN IPC worker (receives NavSummary from surveydriver.exe)
        self.stdbin_worker = None

        # Bathy IPC worker (receives BathySummary from surveydriver.exe)
        self.bathy_worker = None

        # Display windows (floating, same process)
        self.ping_fan_window = None
        self.sidescan_window = None
        self.acoustic_window = None

        # TruePix / AcousticImage IPC workers
        self.truepix_worker = None
        self.acoustic_worker = None

        # Mission recording
        missions_folder = self.settings.get("missions", "folder", default="C:/Missions")
        self.mission_manager = MissionManager(missions_folder)
        self._rec_state = None  # None | "idle" | "running" | "paused"
        self._rec_ctrl = RecordingController(control_port=9880)

        # Restore last active mission from settings
        _last_project = self.settings.get("missions", "active_project", default="")
        if _last_project:
            from pathlib import Path
            _project_dir = Path(missions_folder) / _last_project
            if (_project_dir / "project.json").exists():
                try:
                    _project = self.mission_manager.load_project(_project_dir)
                    self.mission_manager.set_active_project(_project)
                    self._rec_state = "idle"
                except Exception:
                    pass

        # Pins manager for manual georeferenced pins
        self.pins_manager = PinsManager(self.settings.get_pins_directory())
        self.current_pins_file = self.settings.get("manual_pins", "current_file", default="")
        self.show_pins_on_map = self.settings.get("manual_pins", "show_on_map", default=True)
        self._gis_layers: dict = {}  # {layer_id: name} — GIS polyline layers on map

        # GeoTIFF tile servers for orthomosaic overlays (multi-layer).
        # Each layer: id -> {path, name, server, port, opacity, visible}
        self.ortho_layers: dict = {}
        self._ortho_next_id = 1
        self._ortho_base_port = 8765
        # Legacy single-layer attrs kept for backward references (unused by the
        # multi-layer flow).
        self.tile_server = None
        self.orthomosaic_opacity = 0.8
        self.current_orthomosaic_path = None

        # Live DTM (bathymetric grid from surveydriver)
        self.dtm_worker = None
        self._dtm_enabled = True   # controlled by DTM toggle button
        self._active_dtm_session = None  # currently active DtmSession
        self._dtm_paused = False         # True while DTM accumulation is paused
        self._dtm_context_dir = None     # which rec folder the DTM bar is browsing (None = preview)
        self._dtm_gradient_css = ""      # CSS gradient for current colormap (sent to JS colorbar)

        # Sensor LED indicators (inline with labels)
        self.gnss_led = None
        self.ahrs_led = None
        self.usbl_led = None
        self.gnss_device_id = None
        self.ahrs_device_id = None
        self.usbl_device_id = None
        # Attitude source devices resolved from the SiNAPS sensor config: heading
        # ('hdg') and roll/pitch ('vrs') can come from different instruments.
        self.hdg_device_id = None
        self.vrs_device_id = None

        # Track sensor online/offline status
        self.sensor_status = {}  # {device_id: "online"/"offline"}

        # Track last data timestamps for "seconds since update"
        self.last_vessel_timestamp = None
        self.last_target_timestamp = None
        self.last_vessel_data = None
        self.last_target_data = None

        # Timer to update "seconds since last update" labels
        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(self._update_elapsed_times)
        self.update_timer.start(1000)  # Update every second

        # Timer for STDBIN nav data (5 Hz)
        self.nav_timer = QTimer(self)
        self.nav_timer.timeout.connect(self._nav_tick)
        self.nav_timer.start(200)

        # Setup UI from generated file
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)

        # Apply global QSS theme before creating components
        theme_name = self.settings.get("display", "theme", default="dark")
        theme_manager.apply(theme_name)

        # Create components (toolbars, right panel, DTM bar, etc.)
        self._create_components()

        # Now refresh inline stylesheets with theme colors (components exist now)
        self._apply_theme()

        # Connect signals
        self._connect_signals()

        # Setup status bar
        self._setup_status_bar()

        # Load window settings
        self._load_window_settings()

        # Load last database configuration if available
        self._load_last_database_config()

        # Launch surveydriver immediately on startup
        self._launch_surveydriver()

        # Start DTM IPC worker immediately so DTM sessions can be displayed
        # even without an active recording (e.g. activating an existing session).
        self._start_dtm_worker()

        print("[MainWindow] Initialized")

    def _create_components(self):
        """Create and add main components"""

        # Create Map Viewer with settings manager for configurable limits
        self.map_viewer = MapViewer(settings_manager=self.settings)

        # Add map viewer to container (fullscreen)
        self.ui.mapViewerLayout.addWidget(self.map_viewer)

        # Connect map signals for pin interactions
        self.map_viewer.mapReady.connect(self._on_map_ready)
        self.map_viewer.mapRightClicked.connect(self._on_map_right_click)
        self.map_viewer.mapRefreshRequested.connect(self.on_refresh_map)
        self.map_viewer.pinEditRequested.connect(self._on_pin_edit_requested)
        self.map_viewer.pinDeleteRequested.connect(self._on_pin_delete_requested)
        self.map_viewer.pinDragEnd.connect(self._on_pin_drag_end)

        # Pins will be loaded when map is ready (via _on_map_ready)

        # Adaptive right panel (mode badge + INS labels)
        self._setup_adaptive_panel()

        # Mission control panel (second toolbar row, includes display buttons)
        self._setup_mission_controls()

        # Move both toolbars inside the map column so dataPanel spans full height
        self._restructure_layout()

        print("[MainWindow] Components created")

    def _restructure_layout(self) -> None:
        """Move both toolbars into the map column so dataPanel is full window height."""

        # Remove both toolbars from QMainWindow's native toolbar area
        self.removeToolBar(self.ui.toolBar)
        self.removeToolBar(self._mission_bar)

        # Expand horizontally to fill the map column, fixed height
        for tb in (self.ui.toolBar, self._mission_bar):
            tb.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        # Detach map container and data panel from the central horizontal layout
        hl = self.ui.horizontalLayout
        hl.removeWidget(self.ui.mapViewerContainer)
        hl.removeWidget(self.ui.dataPanel)

        # Build left column: toolbar1 + toolbar2 + DTM session bar + map (stretches)
        left_col = QWidget()
        left_col.setObjectName("leftColumn")
        left_layout = QVBoxLayout(left_col)
        left_layout.setSpacing(0)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.ui.toolBar)
        left_layout.addWidget(self._mission_bar)
        left_layout.addWidget(self._dtm_session_bar)
        left_layout.addWidget(self.ui.mapViewerContainer, stretch=1)

        # removeToolBar() hides the widget — restore visibility
        self.ui.toolBar.show()
        self._mission_bar.show()

        # Rebuild central layout: left column (stretches) | data panel (fixed width)
        hl.addWidget(left_col, stretch=1)
        hl.addWidget(self.ui.dataPanel)

    def _connect_signals(self):
        """Connect UI signals to handlers"""

        # Menu actions - File
        self.ui.actionOpenDatabase.triggered.connect(self.on_open_database)
        self.ui.actionExportCSV.triggered.connect(self.on_export_csv)
        self.ui.actionExit.triggered.connect(self.close)

        # Menu actions - View
        self.ui.actionFullScreen.toggled.connect(self.on_toggle_fullscreen)

        # Menu actions - Tools
        self.ui.actionSettings.triggered.connect(self.on_open_settings)
        self.ui.actionAddPin.triggered.connect(self.on_add_pin)
        self.ui.actionManagePins.triggered.connect(self.on_manage_pins)
        self.ui.actionRefreshMap.triggered.connect(self.on_refresh_map)

        # Menu actions - Help
        self.ui.actionAbout.triggered.connect(self.on_about)
        self.ui.actionDocumentation.triggered.connect(self.on_documentation)

        # Toolbar actions
        self.ui.actionStart.triggered.connect(self.on_start)
        self.ui.actionPause.triggered.connect(self.on_pause)
        self.ui.actionStop.triggered.connect(self.on_stop)
        self.ui.actionRefresh.triggered.connect(self.on_refresh_map)

        # Add orthomosaic menu items programmatically
        self._setup_orthomosaic_menu()

        print("[MainWindow] Signals connected")

    def _setup_orthomosaic_menu(self):
        """Setup orthomosaic menu items in File menu (multi-layer)."""
        # Add (one or more) orthomosaics — additive, each becomes its own layer.
        self.actionLoadOrthomosaic = QAction("Aggiungi Ortomosaico...", self)
        self.actionLoadOrthomosaic.triggered.connect(self.on_add_orthomosaic)

        # Toggle the dockable orthomosaics panel (checkable).
        self.actionOrthoPanel = QAction("Pannello Ortomosaici", self)
        self.actionOrthoPanel.setCheckable(True)
        self.actionOrthoPanel.setChecked(True)
        self.actionOrthoPanel.triggered.connect(self._toggle_ortho_dock)

        # Remove-all convenience.
        self.actionRemoveOrthomosaic = QAction("Rimuovi tutti gli ortomosaici", self)
        self.actionRemoveOrthomosaic.triggered.connect(self.on_remove_all_orthomosaics)
        self.actionRemoveOrthomosaic.setEnabled(False)

        file_menu = self.ui.menuFile
        exit_action = self.ui.actionExit
        file_menu.insertSeparator(exit_action)
        file_menu.insertAction(exit_action, self.actionLoadOrthomosaic)
        file_menu.insertAction(exit_action, self.actionOrthoPanel)
        file_menu.insertAction(exit_action, self.actionRemoveOrthomosaic)
        file_menu.insertSeparator(exit_action)

        # Build the dockable side panel now.
        self._setup_ortho_dock()
        print("[MainWindow] Orthomosaic menu + dock added")

    def _setup_ortho_dock(self):
        """Create the dockable 'Ortomosaici' side panel."""
        from PySide6.QtWidgets import QDockWidget
        from src.gui.ortho_panel import OrthoPanel
        self.ortho_panel = OrthoPanel()
        self.ortho_panel.addRequested.connect(self.on_add_orthomosaic)
        self.ortho_panel.removeRequested.connect(self._on_ortho_remove)
        self.ortho_panel.opacityChanged.connect(self._on_ortho_opacity)
        self.ortho_panel.visibilityChanged.connect(self._on_ortho_visibility)

        self.ortho_dock = QDockWidget("Ortomosaici", self)
        self.ortho_dock.setObjectName("orthoDock")
        self.ortho_dock.setWidget(self.ortho_panel)
        self.ortho_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.ortho_dock)
        # Keep the menu check in sync when the user closes the dock via its ✕.
        self.ortho_dock.visibilityChanged.connect(
            lambda v: self.actionOrthoPanel.setChecked(v))
        self.ortho_dock.hide()               # hidden until the user wants it
        self.actionOrthoPanel.setChecked(False)

    def _toggle_ortho_dock(self, checked: bool):
        self.ortho_dock.setVisible(checked)

    def _setup_status_bar(self):
        """Setup status bar with labels"""

        # Status label
        self.status_label = QLabel("Ready")
        self.ui.statusbar.addWidget(self.status_label)

        # Vessel count label
        self.vessel_label = QLabel("Vessel: 0")
        self.ui.statusbar.addPermanentWidget(self.vessel_label)

        # Drone count label
        self.drone_label = QLabel("Drone: 0")
        self.ui.statusbar.addPermanentWidget(self.drone_label)

        # Distance label
        self.distance_label = QLabel("Distance: -")
        self.ui.statusbar.addPermanentWidget(self.distance_label)

    def _apply_theme(self):
        """Apply the selected theme to the QApplication and refresh all inline styles."""
        theme_name = self.settings.get("display", "theme", default="dark")
        theme_manager.apply(theme_name)
        self._apply_font_settings()
        self._refresh_inline_styles(theme_name)

    def _refresh_inline_styles(self, theme_name: str) -> None:
        """Re-apply all hardcoded inline stylesheets to match the current theme."""
        p = theme_manager.PALETTE.get(theme_name, theme_manager.PALETTE["dark"])
        bg      = p["bg"]
        bg2     = p["bg2"]
        bg3     = p["bg3"]
        bg4     = p["bg4"]
        border  = p["border"]
        text    = p["text"]
        dim     = p["text_dim"]
        accent  = p["accent"]

        # ── INS panel header labels ───────────────────────────────────────────
        for attr in ("_ins_att_header", "_ins_pos_header",
                     "_ins_dvl_header", "_ins_dist_header"):
            lbl = getattr(self, attr, None)
            if lbl:
                lbl.setStyleSheet(
                    f"QLabel {{ font-size: 14px; font-weight: bold; color: {text}; margin-top: 10px; }}"
                )

        # ── INS groupbox (Blucy green title stays, update border/bg) ─────────
        if hasattr(self, "_ins_groupbox"):
            self._ins_groupbox.setStyleSheet(f"""
                QGroupBox {{
                    font-size: 13px; font-weight: bold; color: #4CAF50;
                    border: 1px solid {border}; border-radius: 4px; margin-top: 8px;
                    background-color: {bg};
                }}
                QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px; }}
            """)

        # ── INS status label ──────────────────────────────────────────────────
        if hasattr(self, "_ins_status_lbl"):
            self._ins_status_lbl.setStyleSheet(
                f"QLabel {{ font-size: 11px; color: {dim}; margin-top: 8px; }}"
            )

        # ── Mission toolbar bar ────────────────────────────────────────────────
        if hasattr(self, "_mission_bar"):
            self._mission_bar.setStyleSheet(
                f"QToolBar {{ background: {bg2}; border-bottom: 1px solid {border}; "
                f"spacing: 4px; padding: 2px 6px; }}"
            )

        # ── Mission status label ──────────────────────────────────────────────
        if hasattr(self, "_mission_status_lbl"):
            self._mission_status_lbl.setStyleSheet(
                f"QLabel {{ font-size: 11px; color: {dim}; padding-left: 6px; }}"
            )

        # ── Mission toolbar separators ────────────────────────────────────────
        for sep_attr in ("_sep1", "_sep2"):
            sep = getattr(self, sep_attr, None)
            if sep:
                sep.setStyleSheet(f"color: {border};")

        # ── Display buttons (Ping Fan / Sidescan / Acoustic / DTM) ───────────
        _display_btn = (
            f"QPushButton {{ font-size: 11px; padding: 3px 10px; "
            f"background: {bg4}; color: {dim}; border: 1px solid {border}; border-radius: 3px; }}"
            f"QPushButton:hover {{ background: {bg3}; }}"
            f"QPushButton:checked {{ background: {accent}22; color: {accent}; border-color: {accent}; }}"
        )
        for attr in ("_btn_ping_fan", "_btn_sidescan", "_btn_acoustic", "_btn_dtm"):
            btn = getattr(self, attr, None)
            if btn:
                btn.setStyleSheet(_display_btn)

        # ── DTM session bar ───────────────────────────────────────────────────
        if hasattr(self, "_dtm_session_bar"):
            self._dtm_session_bar.setStyleSheet(
                f"QWidget#dtmSessionBar {{ background: {bg2}; border-bottom: 1px solid {border}; }}"
            )

        for lbl_attr in ("_dtm_ctx_lbl", "_dtm_lbl"):
            lbl = getattr(self, lbl_attr, None)
            if lbl:
                lbl.setStyleSheet(f"QLabel {{ font-size: 11px; color: {dim}; }}")

        _combo_style = (
            f"QComboBox {{ font-size: 11px; background: {bg3}; color: {text}; "
            f"border: 1px solid {border}; border-radius: 3px; padding: 1px 4px; min-height: 20px; }}"
            f"QComboBox::drop-down {{ border: none; }}"
            f"QComboBox QAbstractItemView {{ background: {bg3}; color: {text}; "
            f"selection-background-color: {accent}; }}"
        )
        for combo_attr in ("_dtm_ctx_combo", "_dtm_combo"):
            combo = getattr(self, combo_attr, None)
            if combo:
                combo.setStyleSheet(_combo_style)

        _dtm_btn = (
            f"QPushButton {{ font-size: 11px; padding: 2px 10px; "
            f"background: {bg4}; color: {text}; border: 1px solid {border}; border-radius: 3px; }}"
            f"QPushButton:hover {{ background: {bg3}; }}"
            f"QPushButton:disabled {{ color: {dim}; border-color: {border}; }}"
        )
        _del_btn = (
            f"QPushButton {{ font-size: 11px; padding: 2px 10px; "
            f"background: {bg4}; color: #cc4444; border: 1px solid {border}; border-radius: 3px; }}"
            f"QPushButton:hover {{ background: {bg4}; border-color: #cc4444; }}"
            f"QPushButton:disabled {{ color: {dim}; border-color: {border}; }}"
        )
        for btn_attr in ("_btn_dtm_new", "_btn_dtm_activate", "_btn_dtm_pause"):
            btn = getattr(self, btn_attr, None)
            if btn:
                btn.setStyleSheet(_dtm_btn)
        if hasattr(self, "_btn_dtm_delete"):
            self._btn_dtm_delete.setStyleSheet(_del_btn)

        if hasattr(self, "_dtm_session_status"):
            self._dtm_session_status.setStyleSheet(
                f"QLabel {{ font-size: 11px; color: {dim}; padding-left: 4px; min-width: 160px; }}"
            )

        # ── UI-generated widgets (main_window_ui.py — hardcoded dark colors) ──

        # Right data panel background
        if hasattr(self, "ui"):
            self.ui.dataPanel.setStyleSheet(
                f"QWidget#dataPanel {{ background-color: {bg}; border-left: 1px solid {border}; }}"
            )

            # Section header labels (color: #ffffff → theme text)
            _hdr = f"QLabel {{ font-size: 12px; font-weight: bold; color: {text}; margin-top: 8px; }}"
            for attr in ("attitudeHeader", "positionHeader", "positionHeader_target",
                         "xyzHeaderLabel", "nedHeaderLabel", "signalHeaderLabel"):
                lbl = getattr(self.ui, attr, None)
                if lbl:
                    lbl.setStyleSheet(_hdr)

            # Dim value labels (color: #dddddd / #aaaaaa → theme dim)
            _val = f"QLabel {{ font-size: 11px; color: {dim}; }}"
            for attr in ("timestampLabel", "timestampLabel_target",
                         "geoCoordLabel", "xyzLabel", "nedLabel",
                         "rssiLabel", "integrityLabel", "accuracyLabel"):
                lbl = getattr(self.ui, attr, None)
                if lbl:
                    lbl.setStyleSheet(_val)

            # GroupBox borders — inherit from global QSS but remove leftover dark bg
            for gb in ("groupBox", "groupBox_2"):
                box = getattr(self.ui, gb, None)
                if box:
                    box.setStyleSheet(
                        f"QGroupBox {{ background-color: {bg}; color: {dim}; "
                        f"border: 1px solid {border}; border-radius: 4px; "
                        f"margin-top: 8px; font-weight: bold; }}"
                        f"QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px; }}"
                    )

            # "Waiting for data..." placeholder label (if present)
            waiting = getattr(self.ui, "waitingLabel", None)
            if waiting:
                waiting.setStyleSheet(f"QLabel {{ font-size: 11px; color: {dim}; font-style: italic; }}")

    def _apply_font_settings(self):
        """Apply font size + theme text color to data labels."""
        font_size = self.settings.get("display", "data_font_size", default=12)
        theme_name = self.settings.get("display", "theme", default="dark")
        text_color = theme_manager.text_color(theme_name)

        # Define all data labels that should use the configurable font
        data_labels = [
            # Vessel data labels
            self.ui.latitudeLabel,
            self.ui.longitudeLabel,
            self.ui.altitudeLabel,
            self.ui.fixTypeLabel,
            self.ui.rollLabel,
            self.ui.pitchLabel,
            self.ui.headingLabel,
            # Target data labels
            self.ui.latitudeLabel_2,
            self.ui.altitudeLabel_2,
        ]

        # INS panel value labels (exist only after _setup_adaptive_panel)
        ins_value_labels = []
        for attr in ('_ins_heading_lbl', '_ins_roll_lbl', '_ins_pitch_lbl',
                     '_ins_lat_lbl', '_ins_lon_lbl', '_ins_alt_lbl',
                     '_ins_depth_lbl', '_ins_dvlalt_lbl',
                     '_ins_pa200_lbl', '_ins_dist_lbl',
                     '_ins_att_header', '_ins_pos_header',
                     '_ins_dvl_header', '_ins_dist_header'):
            if hasattr(self, attr):
                ins_value_labels.append(getattr(self, attr))

        # Apply font size + theme color to all data labels
        for label in data_labels + ins_value_labels:
            label.setStyleSheet(
                f"QLabel {{ font-size: {font_size}px; font-weight: bold; color: {text_color}; }}"
            )

        print(f"[MainWindow] Applied font size {font_size}px, theme '{theme_name}' to data labels")

    def _load_window_settings(self):
        """Load window geometry and state from settings"""
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry()  # excludes taskbar

        default_w = min(1400, avail.width())
        default_h = min(avail.height(), avail.height() - 40)  # leave 40px margin

        width  = self.settings.get("gui", "window_width",  default=default_w)
        height = self.settings.get("gui", "window_height", default=default_h)

        # Clamp to available screen — never start taller/wider than the screen
        width  = min(width,  avail.width())
        height = min(height, avail.height())

        self.resize(width, height)

        # Centre the window on first run (no saved position yet)
        x = avail.x() + (avail.width()  - width)  // 2
        y = avail.y() + (avail.height() - height) // 2
        self.move(x, y)

    def _save_window_settings(self):
        """Save window geometry to settings"""

        self.settings.set("gui", "window_width", value=self.width())
        self.settings.set("gui", "window_height", value=self.height())
        self.settings.save_settings()

    def _load_last_database_config(self):
        """
        Load the last used database configuration from settings at startup.
        This initializes the data panels with vessel/target information.
        """
        db_path = self.settings.get("database", "db_path")
        if db_path:
            print(f"[MainWindow] Loading last database config from: {db_path}")
            self._load_database_config(db_path)
        else:
            print("[MainWindow] No previous database configured")

    def _load_database_config(self, db_path: str):
        """
        Load database configuration and update data panels.
        Called at startup and when database changes.

        Args:
            db_path: Path to database file
        """
        try:
            # Read database configuration
            config = DatabaseConfig(db_path)
            if not config.read_config():
                print(f"[MainWindow] Failed to read config from: {db_path}")
                return

            # Store config
            self.db_config = config

            # Update status bar
            import os
            db_name = os.path.basename(db_path)
            self.status_label.setText(f"Database: {db_name}")

            # Get vessels and targets
            vessels = config.get_vessel_targets()
            usbl_targets = config.get_usbl_targets()

            print(f"[MainWindow] Loaded config: {len(vessels)} vessels, {len(usbl_targets)} USBL targets")

            # Initialize sensor LEDs with devices
            self._initialize_sensors_panel()

            # Initialize panels with database info
            if vessels:
                vessel = vessels[0]  # Use first vessel
                self._initialize_vessel_panel(vessel)

            if usbl_targets:
                target = usbl_targets[0]  # Use first target
                self._initialize_target_panel(target)

            # Reset counters
            self.vessel_label.setText(f"Vessel: {len(vessels)}")
            self.drone_label.setText(f"Drone: {len(usbl_targets)}")
            self.distance_label.setText("Distance: -")

        except Exception as e:
            print(f"[MainWindow] Error loading database config: {e}")
            import traceback
            traceback.print_exc()

    # =========================================================================
    # MENU ACTIONS - File
    # =========================================================================

    def on_open_database(self):
        """Handle File > Open Database"""
        print("[MainWindow] Open Database")
        # Open settings dialog
        self.on_open_settings()

    def on_export_csv(self):
        """Handle File > Export CSV"""
        print("[MainWindow] Export CSV")
        QMessageBox.information(self, "Export CSV", "CSV Export feature coming soon!")

    def _alloc_ortho_port(self) -> int:
        """Return the lowest free port in the orthomosaic range (one server/layer)."""
        used = {lyr["port"] for lyr in self.ortho_layers.values()}
        port = self._ortho_base_port
        while port in used:
            port += 1
        return port

    def on_add_orthomosaic(self):
        """Handle 'Aggiungi Ortomosaico' — one or more files, each its own layer."""
        if not HAS_RASTERIO:
            QMessageBox.warning(
                self, "Dipendenza Mancante",
                "Per caricare ortomosaici GeoTIFF è necessario installare rasterio.\n\n"
                "Esegui: pip install rasterio Pillow\n\n"
                "Nota: Su Windows potrebbe essere necessario installare i binari GDAL."
            )
            return

        file_paths, _ = QFileDialog.getOpenFileNames(
            self, "Seleziona Ortomosaico GeoTIFF (puoi selezionarne più d'uno)",
            "", "GeoTIFF Files (*.tif *.tiff);;All Files (*)"
        )
        if not file_paths:
            return

        # Make sure the dock is visible so the user sees the new layers.
        self.ortho_dock.show()
        self.actionOrthoPanel.setChecked(True)

        added = 0
        for file_path in file_paths:
            if self._add_orthomosaic_file(file_path):
                added += 1
        if added:
            self.actionRemoveOrthomosaic.setEnabled(True)
            self.status_label.setText(
                f"{added} ortomosaico/i caricato/i "
                f"({len(self.ortho_layers)} attivi)")

    def _add_orthomosaic_file(self, file_path: str) -> bool:
        """Create a dedicated tile server for one GeoTIFF and add it as a layer."""
        import os
        port = self._alloc_ortho_port()
        server = GeoTiffTileServer(port=port)
        server.start()
        if not server.load_geotiff(file_path):
            server.stop()
            QMessageBox.critical(
                self, "Errore",
                f"Impossibile caricare il file GeoTIFF:\n{file_path}\n\n"
                "Assicurati che sia un GeoTIFF valido con georeferenziazione."
            )
            return False

        layer_id = self._ortho_next_id
        self._ortho_next_id += 1
        opacity = 0.8
        name = os.path.basename(file_path)
        self.ortho_layers[layer_id] = {
            "path": file_path, "name": name, "server": server,
            "port": port, "opacity": opacity, "visible": True,
        }

        # Apply current colormap / depth-range settings to this server (single-band).
        self._apply_ortho_vis_to_server(server)

        bounds = server.get_bounds()
        tile_url = server.get_tile_url()
        # Fit to the first layer only, so adding more doesn't keep jumping the view.
        fit = (len(self.ortho_layers) == 1)
        self.map_viewer.add_ortho_layer(layer_id, tile_url, bounds, opacity, fit)

        # Colorbar: show it for single-band bathymetry rasters.
        depth_range = server.get_depth_range()
        if depth_range is not None and getattr(server, "dataset", None) is not None \
                and server.dataset.count == 1:
            self.map_viewer.set_colorbar(depth_range[0], depth_range[1],
                                         self._dtm_gradient_css)

        self.ortho_panel.add_layer(layer_id, name, opacity)
        print(f"[MainWindow] Ortho layer {layer_id} added: {name} (port {port})")
        return True

    def _on_ortho_remove(self, layer_id: int):
        """Remove a single orthomosaic layer (from the panel ✕ or menu)."""
        lyr = self.ortho_layers.pop(layer_id, None)
        if lyr is None:
            return
        self.map_viewer.remove_ortho_layer(layer_id)
        try:
            lyr["server"].stop()
        except Exception:
            pass
        self.ortho_panel.remove_layer(layer_id)
        if not self.ortho_layers:
            self.actionRemoveOrthomosaic.setEnabled(False)
            # Drop the colorbar only if the live DTM isn't using it.
            if not getattr(self, "_dtm_enabled", False):
                self.map_viewer.remove_colorbar()
        self.status_label.setText(f"Ortomosaico rimosso ({lyr['name']})")

    def on_remove_all_orthomosaics(self):
        """Remove every orthomosaic layer."""
        for layer_id in list(self.ortho_layers.keys()):
            self._on_ortho_remove(layer_id)
        self.status_label.setText("Tutti gli ortomosaici rimossi")

    def _on_ortho_opacity(self, layer_id: int, opacity: float):
        lyr = self.ortho_layers.get(layer_id)
        if lyr is not None:
            lyr["opacity"] = opacity
            self.map_viewer.set_ortho_layer_opacity(layer_id, opacity)

    def _on_ortho_visibility(self, layer_id: int, visible: bool):
        lyr = self.ortho_layers.get(layer_id)
        if lyr is not None:
            lyr["visible"] = visible
            self.map_viewer.set_ortho_layer_visibility(layer_id, visible)

    # =========================================================================
    # MENU ACTIONS - View
    # =========================================================================

    def on_toggle_fullscreen(self, fullscreen: bool):
        """Handle View > Full Screen"""
        if fullscreen:
            self.showFullScreen()
        else:
            self.showNormal()

    # =========================================================================
    # MENU ACTIONS - Tools
    # =========================================================================

    def on_open_settings(self):
        """Handle Tools > Settings"""
        print("[MainWindow] Open Settings Dialog")

        # Create and show settings dialog
        dialog = SettingsDialog(self.settings, self)
        dialog.settingsApplied.connect(self.on_settings_changed)
        dialog.droneTrailStyleChanged.connect(self._on_drone_trail_style_changed)
        dialog.trailOptionsChanged.connect(self._apply_trail_options)
        dialog.missionActivated.connect(self._on_mission_activated)
        dialog.projectConfigChanged.connect(self._on_project_config_changed)

        if dialog.exec():
            print("[MainWindow] Settings dialog accepted")
        else:
            print("[MainWindow] Settings dialog cancelled")

    def on_add_pin(self):
        """Handle Tools > Add Manual Pin (uses map center)"""
        print("[MainWindow] Add Pin from menu")

        # Get map center coordinates (default to Rome if not available)
        # Note: In a real implementation, we'd get actual map center from JS
        # For now, use last vessel position or default
        lat = 41.9028
        lon = 12.4964

        if self.last_vessel_data:
            lat = self.last_vessel_data.get('lat', lat)
            lon = self.last_vessel_data.get('lon', lon)

        self._open_pin_dialog(lat, lon)

    def on_manage_pins(self):
        """Handle Tools > Manage Pins"""
        print("[MainWindow] Manage Pins")

        dialog = PinsManagerDialog(
            self.pins_manager,
            show_pins_on_map=self.show_pins_on_map,
            gis_layers=self._gis_layers,
            parent=self
        )

        # Connect signals
        dialog.pinsChanged.connect(self._on_pins_changed)
        dialog.centerOnPin.connect(self._on_center_on_pin)
        dialog.gisLayerRequested.connect(self._on_gis_layer_requested)
        dialog.gisLayerRemoved.connect(self._on_gis_layer_removed)

        # Set current file if any
        if self.current_pins_file:
            dialog.set_current_file(self.current_pins_file)

        dialog.exec()

        # Update show pins setting
        self.show_pins_on_map = dialog.get_show_pins()
        self.settings.set("manual_pins", "show_on_map", value=self.show_pins_on_map)

        # Update current file
        new_file = dialog.get_current_file()
        if new_file != self.current_pins_file:
            self.current_pins_file = new_file
            self.settings.set("manual_pins", "current_file", value=new_file or "")

        # Persist to disk (settings.set only updates the in-memory dict)
        self.settings.save_settings()

        # Sync GIS layers state
        self._gis_layers = dialog.get_gis_layers()

        # Refresh pins on map
        self._load_pins_on_map()

    def _on_map_right_click(self, lat: float, lon: float):
        """Handle right-click on map for adding a pin."""
        print(f"[MainWindow] Map right-click at {lat:.6f}, {lon:.6f}")
        self._open_pin_dialog(lat, lon)

    def _open_pin_dialog(self, lat: float, lon: float):
        """Open dialog to create a new pin at the given coordinates."""
        # Ensure we have a pin file
        if not self.current_pins_file:
            # Create a default file if none exists
            files = self.pins_manager.list_pin_files()
            if files:
                self.current_pins_file = files[0]
                self.pins_manager.set_current_file(self.current_pins_file)
            else:
                # Create new default file
                from datetime import datetime
                default_name = f"pins_{datetime.now().strftime('%Y%m%d')}"
                self.current_pins_file = self.pins_manager.create_new_file(default_name)

            if self.current_pins_file:
                self.settings.set("manual_pins", "current_file", value=self.current_pins_file)

        if not self.current_pins_file:
            QMessageBox.warning(
                self,
                "Errore",
                "Impossibile creare il file pin."
            )
            return

        # Open pin dialog
        dialog = PinDialog(lat, lon, parent=self)

        if dialog.exec():
            pin_data = dialog.get_pin_data()
            pin_id = self.pins_manager.add_pin(self.current_pins_file, pin_data)

            if pin_id:
                self.status_label.setText(f"Pin '{pin_data.get('title', '')}' aggiunto")
                self._load_pins_on_map()
            else:
                QMessageBox.warning(
                    self,
                    "Errore",
                    "Impossibile salvare il pin."
                )

    def _on_pins_changed(self):
        """Handle pins changed signal from PinsManagerDialog."""
        self._load_pins_on_map()

    def _on_gis_layer_requested(self, layer_id: str, geojson_str: str):
        """Load a GIS polyline layer on the map."""
        layer_name = self._gis_layers.get(layer_id, layer_id)
        self.map_viewer.update_gis_layer(layer_id, layer_name, geojson_str)
        print(f"[MainWindow] GIS layer loaded: {layer_id}")

    def _on_gis_layer_removed(self, layer_id: str):
        """Remove a GIS polyline layer from the map."""
        self._gis_layers.pop(layer_id, None)
        self.map_viewer.remove_gis_layer(layer_id)
        print(f"[MainWindow] GIS layer removed: {layer_id}")

    def _on_map_ready(self):
        """Handle map ready signal - load pins now that map is ready."""
        print("[MainWindow] Map is ready, will load pins after short delay...")
        # Use QTimer to delay slightly, ensuring JavaScript bridge is fully connected
        QTimer.singleShot(100, self._delayed_load_pins)

    def _delayed_load_pins(self):
        """Load pins after a short delay to ensure bridge is ready."""
        print("[MainWindow] Loading pins now (delayed)...")
        try:
            self._load_pins_on_map()
            # Apply drone trail style and appearance from config
            self._apply_drone_trail_style()
            self._apply_trail_options()
        except Exception as e:
            print(f"[MainWindow] ERROR loading pins: {e}")
            import traceback
            traceback.print_exc()

    def _apply_drone_trail_style(self):
        """Apply drone trail style from config."""
        style = self.settings.get("map_display", "drone_trail_style", default="line")
        print(f"[MainWindow] Applying drone trail style: {style}")
        self.map_viewer.set_drone_trail_style(style)

    def _apply_trail_options(self):
        """Apply trail appearance options (color, weight, opacity, marker color) from config."""
        options = {
            "drone": {
                "color":       self.settings.get("trail", "drone_color",        default="#cc0000"),
                "lineWeight":  self.settings.get("trail", "drone_line_weight",  default=2),
                "pointRadius": self.settings.get("trail", "drone_point_radius", default=3),
                "opacity":     self.settings.get("trail", "drone_opacity",      default=0.8),
                "markerColor": self.settings.get("trail", "drone_marker_color", default="#cc0000"),
            },
            "vessel": {
                "color":       self.settings.get("trail", "vessel_color",        default="#0066cc"),
                "lineWeight":  self.settings.get("trail", "vessel_line_weight",  default=2),
                "opacity":     self.settings.get("trail", "vessel_opacity",      default=0.7),
                "markerColor": self.settings.get("trail", "vessel_marker_color", default="#0066cc"),
            },
        }
        self.map_viewer.set_trail_options(options)

    def _on_drone_trail_style_changed(self, style: str):
        """Handle drone trail style change from settings panel (immediate update)."""
        print(f"[MainWindow] Drone trail style changed to: {style}")
        self.map_viewer.set_drone_trail_style(style)

    def _on_center_on_pin(self, lat: float, lon: float):
        """Center map on a specific pin location."""
        self.map_viewer.center_on_location(lat, lon, zoom=17)

    def _load_pins_on_map(self):
        """Load pins from current file and display on map."""
        print(f"[MainWindow] _load_pins_on_map called - show_pins_on_map={self.show_pins_on_map}, current_pins_file={self.current_pins_file}")

        if not self.show_pins_on_map:
            # Clear pins if visibility is off
            print("[MainWindow] Pins visibility is off, clearing pins")
            self.map_viewer.update_pins([])
            return

        if not self.current_pins_file:
            # Try to load from settings or use first available
            self.current_pins_file = self.settings.get("manual_pins", "current_file", default="")
            print(f"[MainWindow] Loaded current_pins_file from settings: '{self.current_pins_file}'")
            if not self.current_pins_file:
                files = self.pins_manager.list_pin_files()
                print(f"[MainWindow] No file in settings, found {len(files)} files: {files}")
                if files:
                    self.current_pins_file = files[0]
                    print(f"[MainWindow] Using first file: {self.current_pins_file}")

        if self.current_pins_file:
            print(f"[MainWindow] Loading pins from file: {self.current_pins_file}")
            pins = self.pins_manager.get_all_pins(self.current_pins_file)
            print(f"[MainWindow] Got {len(pins)} pins from PinsManager")
            if pins:
                print(f"[MainWindow] First pin: {pins[0]}")
            self.map_viewer.update_pins(pins)
            print(f"[MainWindow] Sent {len(pins)} pins to map_viewer")
        else:
            print("[MainWindow] No pins file available")
            self.map_viewer.update_pins([])

    def _on_pin_edit_requested(self, pin_id: str):
        """Handle pin edit request from map context menu."""
        print(f"[MainWindow] Edit pin requested: {pin_id}")

        if not self.current_pins_file:
            return

        pin = self.pins_manager.get_pin_by_id(self.current_pins_file, pin_id)
        if not pin:
            QMessageBox.warning(self, "Errore", "Pin non trovato.")
            return

        dialog = PinDialog(
            lat=pin.get("lat", 0),
            lon=pin.get("lon", 0),
            parent=self,
            existing_pin=pin
        )

        if dialog.exec():
            pin_data = dialog.get_pin_data()
            if self.pins_manager.update_pin(self.current_pins_file, pin_id, pin_data):
                self.status_label.setText(f"Pin '{pin_data.get('title', '')}' modificato")
                self._load_pins_on_map()
            else:
                QMessageBox.warning(self, "Errore", "Impossibile salvare le modifiche.")

    def _on_pin_delete_requested(self, pin_id: str):
        """Handle pin delete request from map context menu."""
        print(f"[MainWindow] Delete pin requested: {pin_id}")

        if not self.current_pins_file:
            return

        pin = self.pins_manager.get_pin_by_id(self.current_pins_file, pin_id)
        if not pin:
            QMessageBox.warning(self, "Errore", "Pin non trovato.")
            return

        reply = QMessageBox.question(
            self,
            "Conferma Eliminazione",
            f"Eliminare il pin '{pin.get('title', 'Senza titolo')}'?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            if self.pins_manager.delete_pin(self.current_pins_file, pin_id):
                self.status_label.setText("Pin eliminato")
                self._load_pins_on_map()
            else:
                QMessageBox.warning(self, "Errore", "Impossibile eliminare il pin.")

    def _on_pin_drag_end(self, pin_id: str, new_lat: float, new_lon: float):
        """Handle pin drag end - ask for confirmation to save new position."""
        print(f"[MainWindow] Pin drag end: {pin_id} -> {new_lat:.6f}, {new_lon:.6f}")

        if not self.current_pins_file:
            self._load_pins_on_map()  # Reset position
            return

        pin = self.pins_manager.get_pin_by_id(self.current_pins_file, pin_id)
        if not pin:
            self._load_pins_on_map()  # Reset position
            return

        reply = QMessageBox.question(
            self,
            "Conferma Spostamento",
            f"Spostare il pin '{pin.get('title', 'Senza titolo')}' nella nuova posizione?\n\n"
            f"Nuova posizione:\n"
            f"Lat: {new_lat:.6f}\n"
            f"Lon: {new_lon:.6f}",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            # Update pin position
            pin["lat"] = new_lat
            pin["lon"] = new_lon
            if self.pins_manager.update_pin(self.current_pins_file, pin_id, pin):
                self.status_label.setText(f"Pin '{pin.get('title', '')}' spostato")
                self._load_pins_on_map()
            else:
                QMessageBox.warning(self, "Errore", "Impossibile salvare la nuova posizione.")
                self._load_pins_on_map()  # Reset position
        else:
            # User cancelled - reload pins to reset position
            self._load_pins_on_map()

    def on_refresh_map(self):
        """Handle Tools > Refresh Map"""
        print("[MainWindow] Refresh Map")
        self.map_viewer.update_map()
        self.status_label.setText("Map refreshed")

    # =========================================================================
    # MENU ACTIONS - Help
    # =========================================================================

    def on_about(self):
        """Handle Help > About"""
        QMessageBox.about(
            self,
            "About SINAPS Map Viewer",
            "<h3>SINAPS Map Viewer v1.0</h3>"
            "<p>Maritime tracking and visualization system</p>"
            "<p>Vessel and drone position tracking with interactive maps.</p>"
            "<p><b>Built with:</b> Python, PySide6, Folium</p>"
        )

    def on_documentation(self):
        """Handle Help > Documentation"""
        QMessageBox.information(
            self,
            "Documentation",
            "Documentation is available in the docs/ folder.\n\n"
            "Key files:\n"
            "- README.md\n"
            "- docs/PROJECT_STRUCTURE.md\n"
            "- docs/QT_DESIGNER_GUIDE.md"
        )

    # =========================================================================
    # TOOLBAR ACTIONS
    # =========================================================================

    def on_start(self):
        """Handle Start button (also handles Resume)"""

        # If worker is paused, resume it
        if self.db_worker and self.db_worker.isRunning() and self.db_worker.paused:
            print("[MainWindow] Resume monitoring")
            self.db_worker.resume()
            self.status_label.setText("Monitoring...")

            # Update toolbar state
            self.ui.actionStart.setEnabled(False)
            self.ui.actionPause.setEnabled(True)
            return

        print("[MainWindow] Start monitoring")

        # Validate database
        db_path = self.settings.get("database", "db_path")
        if not db_path:
            QMessageBox.warning(
                self,
                "No Database",
                "Please select a database file first.\n"
                "(File > Open Database or Settings Panel)"
            )
            return

        # Get playback mode from settings
        playback_mode = self.settings.get("playback", "mode", default="replay")
        replay_speed = self.settings.get("playback", "replay_speed", default=5.0)

        print(f"[MainWindow] Starting in {playback_mode} mode")

        # Ensure database config is loaded (for mission setup)
        if not self.db_config:
            print("[MainWindow] Config not loaded, loading now...")
            self._load_database_config(db_path)

        if not self.db_config:
            QMessageBox.critical(
                self,
                "Database Error",
                "Failed to read database configuration.\n"
                "The database may be corrupted or incompatible."
            )
            return

        # LIVE MODE: Use WebSocket for vessel position
        if playback_mode == "live":
            print("[MainWindow] Starting LIVE mode with WebSocket")

            # Stop any existing workers
            if self.websocket_worker and self.websocket_worker.isRunning():
                self.websocket_worker.stop()
            if self.db_worker and self.db_worker.isRunning():
                self.db_worker.stop()

            # Load mission settings from database config
            self._load_mission_settings_from_config()

            # Get target IDs from database config
            vessel_ids = []
            drone_ids = []
            if self.db_config:
                vessel_ids = [t['id'] for t in self.db_config.get_vessel_targets()]
                drone_ids = [t['id'] for t in self.db_config.get_usbl_targets()]
                print(f"[MainWindow] Target IDs from DB: vessels={vessel_ids}, drones={drone_ids}")

            # Create and start WebSocket worker with dynamic target IDs
            ws_uri = self.settings.get("websocket", "uri", default="ws://localhost:10005/")
            self.websocket_worker = WebSocketWorker(
                uri=ws_uri,
                vessel_ids=vessel_ids if vessel_ids else None,
                drone_ids=drone_ids if drone_ids else None
            )

            # Connect WebSocket signals
            self.websocket_worker.vessel_data_ready.connect(self.on_websocket_vessel_data)
            self.websocket_worker.drone_data_ready.connect(self.on_websocket_drone_data)
            self.websocket_worker.state_received.connect(self.on_websocket_state)
            self.websocket_worker.einfo_received.connect(self.on_websocket_einfo)
            self.websocket_worker.connection_status.connect(self.on_websocket_status)
            self.websocket_worker.error_occurred.connect(self.on_websocket_error)

            # Start WebSocket worker
            self.websocket_worker.start()

            # Start STDBIN IPC worker first (receives NavSummary from surveydriver.exe)
            self._start_stdbin_worker()

            # Start Bathy IPC worker (receives BathySummary from surveydriver.exe)
            self._start_bathy_worker()

            # Start DTM IPC worker (live bathymetric grid → Leaflet overlay)
            self._start_dtm_worker()

            # Start TruePix and Acoustic Image IPC workers
            self._start_truepix_worker()
            self._start_acoustic_worker()

            # Start MQTT worker if enabled (uses stdbin state to skip duplicate signals)
            self._start_mqtt_worker()

            self.status_label.setText("Live Monitoring (WebSocket)...")

        # REPLAY MODE: Use Database worker
        else:
            print("[MainWindow] Starting REPLAY mode with Database")

            # Stop any existing workers
            if self.websocket_worker and self.websocket_worker.isRunning():
                self.websocket_worker.stop()
            if self.db_worker and self.db_worker.isRunning():
                self.db_worker.stop()

            # Get update interval from settings (in seconds, convert to milliseconds)
            refresh_seconds = self.settings.get("update", "refresh_interval_seconds", default=1.0)
            update_interval_ms = int(refresh_seconds * 1000)

            # Create database worker
            self.db_worker = DatabaseWorker(
                db_path,
                self.db_config,
                mode=DatabaseWorker.MODE_REPLAY,
                update_interval_ms=update_interval_ms
            )

            # Set replay speed
            self.db_worker.set_replay_speed(replay_speed)

            # Connect database signals
            self.db_worker.missionSettingsUpdated.connect(self.on_mission_settings_updated)
            self.db_worker.dataUpdated.connect(self.on_database_data_updated)
            self.db_worker.statisticsUpdated.connect(self.on_database_stats_updated)
            self.db_worker.error.connect(self.on_database_error)
            self.db_worker.playbackProgress.connect(self.on_playback_progress)

            # Start worker
            self.db_worker.start()

            self.status_label.setText(f"Replaying at {replay_speed}x speed...")

        # Update toolbar state
        self.ui.actionStart.setEnabled(False)
        self.ui.actionPause.setEnabled(True)
        self.ui.actionStop.setEnabled(True)

    def on_pause(self):
        """Handle Pause button"""
        print("[MainWindow] Pause monitoring")

        # Pause database worker
        if self.db_worker and self.db_worker.isRunning():
            self.db_worker.pause()

        self.status_label.setText("Paused")

        # Update toolbar state
        self.ui.actionStart.setEnabled(True)
        self.ui.actionPause.setEnabled(False)

    def on_stop(self):
        """Handle Stop button"""
        print("[MainWindow] Stop monitoring")

        # Stop WebSocket worker
        if self.websocket_worker and self.websocket_worker.isRunning():
            self.websocket_worker.stop()
            self.websocket_worker = None

        # Stop MQTT worker
        if self.mqtt_worker and self.mqtt_worker.isRunning():
            self.mqtt_worker.stop()
            self.mqtt_worker = None

        # Stop STDBIN IPC worker
        if self.stdbin_worker and self.stdbin_worker.isRunning():
            self.stdbin_worker.stop()
            self.stdbin_worker = None

        # Stop TruePix / Acoustic IPC workers
        if self.truepix_worker and self.truepix_worker.isRunning():
            self.truepix_worker.stop()
            self.truepix_worker = None
        if self.acoustic_worker and self.acoustic_worker.isRunning():
            self.acoustic_worker.stop()
            self.acoustic_worker = None

        # Stop database worker
        if self.db_worker and self.db_worker.isRunning():
            self.db_worker.stop()
            self.db_worker = None

        self.status_label.setText("Stopped")

        # Clear map
        self.map_viewer.clear()

        # Reset counters
        self.vessel_label.setText("Vessel: 0")
        self.drone_label.setText("Drone: 0")
        self.distance_label.setText("Distance: -")

        # Update toolbar state
        self.ui.actionStart.setEnabled(True)
        self.ui.actionPause.setEnabled(False)
        self.ui.actionStop.setEnabled(False)

    # =========================================================================
    # SETTINGS DIALOG SIGNALS
    # =========================================================================

    @staticmethod
    def _colormap_gradient_css(cmap_name: str, n: int = 8) -> str:
        """Generate a CSS linear-gradient string from a matplotlib colormap name."""
        try:
            import matplotlib as _mpl
            cmap = _mpl.colormaps[cmap_name]
            stops = []
            for i in range(n):
                r, g, b, _ = cmap(i / (n - 1))
                stops.append(f"rgb({int(r*255)},{int(g*255)},{int(b*255)})")
            return "linear-gradient(to bottom," + ",".join(stops) + ")"
        except Exception:
            return ""

    def _apply_dtm_vis_settings(self) -> None:
        """Apply colormap + depth range from settings to dtm_worker and tile_server."""
        cmap = self.settings.get("dtm_vis", "colormap", default="jet_r")
        auto = self.settings.get("dtm_vis", "depth_auto", default=True)
        # User always enters positive values: 0 = surface, larger = deeper
        user_min = float(self.settings.get("dtm_vis", "depth_vmin", default=0.0))
        user_max = float(self.settings.get("dtm_vis", "depth_vmax", default=5.0))
        self._dtm_gradient_css = self._colormap_gradient_css(cmap)

        if self.dtm_worker is not None:
            self.dtm_worker.set_colormap(cmap)
            if auto:
                self.dtm_worker.set_depth_range(None, None)
            else:
                # DTM worker uses positive convention directly
                self.dtm_worker.set_depth_range(user_min, user_max)

        # Apply to every loaded orthomosaic layer (each has its own tile server).
        last_depth_range = None
        for layer_id, lyr in self.ortho_layers.items():
            self._apply_ortho_vis_to_server(lyr["server"])
            # Force Leaflet to reload tiles with the new colormap (versioned URL),
            # keeping the layer's current opacity and not re-fitting the view.
            bounds = lyr["server"].get_bounds()
            tile_url = lyr["server"].get_tile_url()
            self.map_viewer.add_ortho_layer(layer_id, tile_url, bounds,
                                            lyr["opacity"], fit=False)
            dr = lyr["server"].get_depth_range()
            if dr is not None and getattr(lyr["server"], "dataset", None) is not None \
                    and lyr["server"].dataset.count == 1:
                last_depth_range = dr
        if last_depth_range is not None:
            self.map_viewer.set_colorbar(last_depth_range[0], last_depth_range[1],
                                         self._dtm_gradient_css)

    def _apply_ortho_vis_to_server(self, server):
        """Apply the current DTM/ortho colormap + depth-range settings to one server."""
        cmap = self.settings.get("dtm_vis", "colormap", default="jet_r")
        auto = self.settings.get("dtm_vis", "depth_auto", default=True)
        user_min = float(self.settings.get("dtm_vis", "depth_vmin", default=0.0))
        user_max = float(self.settings.get("dtm_vis", "depth_vmax", default=5.0))
        server.set_colormap(cmap)
        if auto:
            server.set_depth_range(None, None)
        elif getattr(server, "_negative_convention", False):
            server.set_depth_range(-user_max, -user_min)
        else:
            server.set_depth_range(user_min, user_max)

    def on_settings_changed(self):
        """Handle settings changed signal from settings dialog"""
        print("[MainWindow] Settings changed")

        # Update status
        self.status_label.setText("Settings updated")

        # Apply theme (QApplication stylesheet) + font/color on data labels
        self._apply_theme()

        # Apply DTM / orthomosaic colormap and depth range
        self._apply_dtm_vis_settings()

        # Refresh mode badge in case use_ins_position changed
        if hasattr(self, 'mode_badge'):
            self._refresh_mode_badge()

        # Check if database was changed and reload configuration
        db_path = self.settings.get("database", "db_path")
        if db_path:
            self._load_database_config(db_path)

    # =========================================================================
    # MQTT WORKER
    # =========================================================================

    def _start_mqtt_worker(self):
        """Start MQTT worker for auxiliary sensors (pa200, miniSVS, miniCT)."""
        mqtt_enabled = self.settings.get("mqtt", "enabled", default=False)
        if not mqtt_enabled:
            print("[MainWindow] MQTT disabled, skipping")
            return

        # Stop any existing MQTT worker
        if self.mqtt_worker and self.mqtt_worker.isRunning():
            self.mqtt_worker.stop()
            self.mqtt_worker = None

        host = self.settings.get("mqtt", "host", default="192.168.29.111")
        port = self.settings.get("mqtt", "port", default=1883)

        print(f"[MainWindow] Starting MQTT worker: {host}:{port} (pa200, miniSVS, miniCT)")

        self.mqtt_worker = MQTTWorker(host, int(port))
        self.mqtt_worker.connection_status.connect(
            lambda msg: self.status_label.setText(f"MQTT: {msg}")
        )
        self.mqtt_worker.error_occurred.connect(
            lambda err: print(f"[MainWindow] MQTT error: {err}")
        )
        self.mqtt_worker.start()

        # Update panel geo coordinates and distance with INS position
        if self.last_target_data is not None:
            self.last_target_data['lat'] = lat
            self.last_target_data['lon'] = lon
        else:
            self.last_target_data = {'target_id': target_id, 'lat': lat, 'lon': lon}

        self.last_target_timestamp = time.time()

        if self.last_vessel_data:
            self._update_target_panel(self.last_target_data, self.last_vessel_data)

    # =========================================================================
    # ADAPTIVE RIGHT PANEL
    # =========================================================================

    def _setup_adaptive_panel(self):
        """Add mode badge and INS section programmatically to the dataPanel."""

        # ── Mode badge ────────────────────────────────────────────────────────
        self.mode_badge = QLabel("● USBL")
        self.mode_badge.setStyleSheet("""
            QLabel {
                font-size: 13px;
                font-weight: bold;
                color: #4CAF50;
                padding: 4px 8px;
                background-color: #1e1e1e;
                border-radius: 4px;
                border: 1px solid #444;
            }
        """)
        self.mode_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Insert at position 0 so it appears above the vessel groupBox
        self.ui.verticalLayout_5.insertWidget(0, self.mode_badge)

        # ── INS groupbox (standalone, parallel to groupBox_2) ────────────────
        self._ins_groupbox = QGroupBox("Blucy")
        self._ins_groupbox.setStyleSheet("""
            QGroupBox {
                font-size: 13px; font-weight: bold; color: #4CAF50;
                border: 1px solid #555; border-radius: 4px; margin-top: 8px;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }
        """)
        ins_layout = QVBoxLayout(self._ins_groupbox)
        ins_layout.setSpacing(2)
        ins_layout.setContentsMargins(8, 16, 8, 8)

        def _mk_label(text):
            lbl = QLabel(text)
            lbl.setStyleSheet(
                "QLabel { font-size: 12px; font-weight: bold; color: #dddddd; }"
            )
            return lbl

        def _mk_header(text):
            lbl = QLabel(text)
            lbl.setStyleSheet(
                "QLabel { font-size: 14px; font-weight: bold; color: #ffffff; margin-top: 10px; }"
            )
            return lbl

        self._ins_att_header  = _mk_header("Phins C3")
        self._ins_heading_lbl = _mk_label("Hdg: -")
        self._ins_roll_lbl    = _mk_label("Roll: -")
        self._ins_pitch_lbl   = _mk_label("Pitch: -")

        self._ins_pos_header  = _mk_header("Posizione INS")
        self._ins_lat_lbl     = _mk_label("Lat: -")
        self._ins_lon_lbl     = _mk_label("Lon: -")
        self._ins_alt_lbl     = _mk_label("Alt: -")

        self._ins_dvl_header  = _mk_header("DVL / Single Beam")
        self._ins_depth_lbl   = _mk_label("Profondità: -")
        self._ins_dvlalt_lbl  = _mk_label("Alt. fondo: -")
        self._ins_pa200_lbl   = _mk_label("Single Beam pa200: -")

        self._ins_dist_header = _mk_header("Distance 2D w.r.t. Vessel")
        self._ins_dist_lbl    = _mk_label("Dist: -")

        # Status indicator — data source + live/no-signal
        self._ins_status_lbl = QLabel("○ NO SIGNAL  |  STDBIN :1886")
        self._ins_status_lbl.setStyleSheet(
            "QLabel { font-size: 11px; color: #888888; margin-top: 8px; }"
        )

        for w in [
            self._ins_att_header, self._ins_heading_lbl,
            self._ins_roll_lbl, self._ins_pitch_lbl,
            self._ins_pos_header, self._ins_lat_lbl,
            self._ins_lon_lbl, self._ins_alt_lbl,
            self._ins_dvl_header, self._ins_depth_lbl,
            self._ins_dvlalt_lbl, self._ins_pa200_lbl,
            self._ins_dist_header, self._ins_dist_lbl,
            self._ins_status_lbl,
        ]:
            ins_layout.addWidget(w)

        # Insert after groupBox_2 in the dataPanel layout (index 2 = after badge + vessel + usbl)
        self.ui.verticalLayout_5.insertWidget(3, self._ins_groupbox)

        # Start hidden; shown when INS mode is active
        self._ins_groupbox.setVisible(False)

        # Apply the configured font size to the new labels immediately
        self._apply_font_settings()

        # Apply initial mode
        self._refresh_mode_badge()

    def _refresh_mode_badge(self):
        """Update mode badge and show/hide panel sections based on current setting."""
        use_ins = self.settings.get("mqtt", "use_ins_position", default=False)
        if use_ins:
            self.mode_badge.setText("● DEAD RECKONING")
            self.mode_badge.setStyleSheet("""
                QLabel {
                    font-size: 13px; font-weight: bold;
                    color: #FF9800; padding: 4px 8px;
                    background-color: #1e1e1e;
                    border-radius: 4px; border: 1px solid #444;
                }
            """)
            self.ui.groupBox_2.setVisible(False)
            self._set_ins_section_visible(True)
        else:
            self.mode_badge.setText("● USBL")
            self.mode_badge.setStyleSheet("""
                QLabel {
                    font-size: 13px; font-weight: bold;
                    color: #4CAF50; padding: 4px 8px;
                    background-color: #1e1e1e;
                    border-radius: 4px; border: 1px solid #444;
                }
            """)
            self.ui.groupBox_2.setVisible(True)
            self._set_ins_section_visible(False)

    def _set_ins_section_visible(self, visible: bool):
        self._ins_groupbox.setVisible(visible)

    # =========================================================================
    # MISSION CONTROLS
    # =========================================================================

    def _setup_mission_controls(self) -> None:
        """Add mission control bar as a second toolbar row below the main toolbar."""

        # Break after first toolbar row, then add mission bar on its own row
        self.addToolBarBreak(Qt.ToolBarArea.TopToolBarArea)
        self._mission_bar = QToolBar("Missione")
        self._mission_bar.setMovable(False)
        self._mission_bar.setStyleSheet(
            "QToolBar { background: #1e1e1e; border-bottom: 1px solid #444; spacing: 4px; padding: 2px 6px; }"
        )
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self._mission_bar)

        def _btn(text, color_hex, hover_hex, text_color="#ffffff"):
            b = QPushButton(text)
            b.setStyleSheet(
                f"QPushButton {{ font-size: 11px; font-weight: bold; padding: 3px 10px; "
                f"background: {color_hex}; color: {text_color}; border: 1px solid #555; border-radius: 3px; }}"
                f"QPushButton:hover {{ background: {hover_hex}; }}"
                f"QPushButton:disabled {{ background: #2a2a2a; color: #555; border-color: #444; }}"
            )
            return b

        self._btn_rec_start = _btn("● REC",   "#6b0000", "#900000", "#ffffff")
        self._btn_rec_pause = _btn("⏸ PAUSA", "#2a2a2a", "#383838", "#e0a000")
        self._btn_rec_stop  = _btn("■ STOP",  "#2a2a2a", "#383838", "#ff6666")

        self._btn_rec_start.clicked.connect(self._on_rec_start)
        self._btn_rec_pause.clicked.connect(self._on_rec_pause)
        self._btn_rec_stop.clicked.connect(self._on_rec_stop)

        # Status label (project + rec state), grows to fill remaining space
        self._mission_status_lbl = QLabel("")
        self._mission_status_lbl.setStyleSheet(
            "QLabel { font-size: 11px; color: #888888; padding-left: 6px; }"
        )

        # Live file-size label (updated every second while recording)
        self._rec_size_lbl = QLabel("")
        self._rec_size_lbl.setStyleSheet(
            "QLabel { font-size: 11px; color: #7fb0d0; padding-left: 6px; }"
        )

        # Separator visual line
        self._sep1 = QFrame()
        self._sep1.setFrameShape(QFrame.Shape.VLine)
        self._sep1.setFrameShadow(QFrame.Shadow.Sunken)
        self._sep1.setStyleSheet("color: #444;")
        sep = self._sep1

        # Separator before display buttons
        self._sep2 = QFrame()
        self._sep2.setFrameShape(QFrame.Shape.VLine)
        self._sep2.setFrameShadow(QFrame.Shadow.Sunken)
        self._sep2.setStyleSheet("color: #444;")
        sep2 = self._sep2

        _display_btn_style = (
            "QPushButton { font-size: 11px; padding: 3px 10px; "
            "background: #2a2a2a; color: #aaaaaa; border: 1px solid #555; border-radius: 3px; }"
            "QPushButton:hover { background: #383838; }"
            "QPushButton:checked { background: #1a3a4a; color: #00c8ff; border-color: #00c8ff; }"
        )

        self._btn_ping_fan = QPushButton("Ping Fan")
        self._btn_ping_fan.setCheckable(True)
        self._btn_ping_fan.setStyleSheet(_display_btn_style)
        self._btn_ping_fan.toggled.connect(self._on_toggle_ping_fan)

        self._btn_sidescan = QPushButton("Sidescan")
        self._btn_sidescan.setCheckable(True)
        self._btn_sidescan.setStyleSheet(_display_btn_style)
        self._btn_sidescan.toggled.connect(self._on_toggle_sidescan)

        self._btn_acoustic = QPushButton("Acoustic")
        self._btn_acoustic.setCheckable(True)
        self._btn_acoustic.setStyleSheet(_display_btn_style)
        self._btn_acoustic.toggled.connect(self._on_toggle_acoustic)

        self._btn_dtm = QPushButton("DTM")
        self._btn_dtm.setCheckable(True)
        self._btn_dtm.setChecked(True)   # visible by default
        self._btn_dtm.setStyleSheet(_display_btn_style)
        self._btn_dtm.toggled.connect(self._on_toggle_dtm)

        self._btn_suite = QPushButton("Suite 3D")
        self._btn_suite.setStyleSheet(_display_btn_style)
        self._btn_suite.clicked.connect(self._on_open_suite)

        self._mission_bar.addWidget(self._btn_rec_start)
        self._mission_bar.addWidget(self._btn_rec_pause)
        self._mission_bar.addWidget(self._btn_rec_stop)
        self._mission_bar.addWidget(sep)
        self._mission_bar.addWidget(self._mission_status_lbl)
        self._mission_bar.addWidget(self._rec_size_lbl)
        self._mission_bar.addWidget(sep2)
        self._mission_bar.addWidget(self._btn_ping_fan)
        self._mission_bar.addWidget(self._btn_sidescan)
        self._mission_bar.addWidget(self._btn_acoustic)
        self._mission_bar.addWidget(self._btn_dtm)
        self._mission_bar.addWidget(self._btn_suite)

        # Initial state
        self._update_mission_ui()

        # DTM session selector row (below mission bar)
        self._build_dtm_session_bar()

    def _on_toggle_ping_fan(self, checked: bool) -> None:
        if checked:
            if self.ping_fan_window is None:
                self.ping_fan_window = PingFanWindow(bathy_worker=self.bathy_worker)
                self.ping_fan_window.windowClosed.connect(
                    lambda: self._btn_ping_fan.setChecked(False)
                )
            if self.bathy_worker is not None:
                self.ping_fan_window.set_worker(self.bathy_worker)
            self.ping_fan_window.show()
            self.ping_fan_window.raise_()
        else:
            if self.ping_fan_window is not None:
                self.ping_fan_window.hide()

    def _on_toggle_sidescan(self, checked: bool) -> None:
        if checked:
            if self.sidescan_window is None and self.truepix_worker is not None:
                self.sidescan_window = SidescanWindow(truepix_worker=self.truepix_worker)
                self.sidescan_window.destroyed.connect(
                    lambda: self._btn_sidescan.setChecked(False)
                )
            if self.sidescan_window is not None:
                self.sidescan_window.show()
                self.sidescan_window.raise_()
        else:
            if self.sidescan_window is not None:
                self.sidescan_window.hide()

    def _on_toggle_acoustic(self, checked: bool) -> None:
        if checked:
            if self.acoustic_window is None and self.acoustic_worker is not None:
                self.acoustic_window = AcousticImageWindow(acoustic_worker=self.acoustic_worker)
                self.acoustic_window.destroyed.connect(
                    lambda: self._btn_acoustic.setChecked(False)
                )
            if self.acoustic_window is not None:
                self.acoustic_window.show()
                self.acoustic_window.raise_()
        else:
            if self.acoustic_window is not None:
                self.acoustic_window.hide()

    def _on_toggle_dtm(self, checked: bool) -> None:
        self._dtm_enabled = checked
        if not checked:
            self.map_viewer.remove_dtm()
            if not self.ortho_layers:
                self.map_viewer.remove_colorbar()

    def _on_open_suite(self) -> None:
        """Launch ProcessingSuite as a fully independent detached process.
        Passes the last recorded HDF5 file path if available."""
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        app_py = os.path.join(root, "src", "processing", "app.py")
        if not os.path.isfile(app_py):
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Suite 3D",
                                f"app.py non trovato:\n{app_py}")
            return

        cmd = [sys.executable, app_py]

        # Pass last HDF5 if there is an active mission recording
        last_h5 = getattr(self, "_last_h5_path", "")
        if last_h5 and os.path.isfile(last_h5):
            cmd += ["--file", last_h5]

        if sys.platform == "win32":
            # CREATE_NEW_CONSOLE gives the suite its own window and makes it
            # independent from Navigator's process group.
            # DETACHED_PROCESS + CREATE_NEW_CONSOLE is invalid (WinError 87).
            flags = subprocess.CREATE_NEW_CONSOLE
        else:
            flags = 0

        try:
            subprocess.Popen(cmd, creationflags=flags, close_fds=True)
            print(f"[MainWindow] ProcessingSuite launched: {' '.join(cmd)}")
        except Exception as e:
            print(f"[MainWindow] Failed to launch ProcessingSuite: {e}")

    # ── DTM session selector ──────────────────────────────────────────────────

    def _build_dtm_session_bar(self) -> None:
        """Build the DTM session selector row shown below the mission bar."""
        self._dtm_session_bar = QWidget()
        self._dtm_session_bar.setObjectName("dtmSessionBar")
        self._dtm_session_bar.setStyleSheet(
            "QWidget#dtmSessionBar { background: #181818; border-bottom: 1px solid #333; }"
        )
        hl = QHBoxLayout(self._dtm_session_bar)
        hl.setSpacing(6)
        hl.setContentsMargins(8, 2, 8, 2)

        self._dtm_ctx_lbl = QLabel("Ctx:")
        self._dtm_ctx_lbl.setStyleSheet("QLabel { font-size: 11px; color: #666; }")
        hl.addWidget(self._dtm_ctx_lbl)
        ctx_lbl = self._dtm_ctx_lbl

        self._dtm_ctx_combo = QComboBox()
        self._dtm_ctx_combo.setStyleSheet(
            "QComboBox { font-size: 11px; background: #222; color: #aaa; "
            "border: 1px solid #444; border-radius: 3px; padding: 1px 4px; min-height: 20px; }"
            "QComboBox::drop-down { border: none; }"
            "QComboBox QAbstractItemView { background: #222; color: #aaa; "
            "selection-background-color: #1a3a4a; }"
        )
        self._dtm_ctx_combo.setMinimumWidth(160)
        self._dtm_ctx_combo.setMaximumWidth(220)
        self._dtm_ctx_combo.currentIndexChanged.connect(self._on_dtm_context_changed)
        hl.addWidget(self._dtm_ctx_combo)

        self._dtm_lbl = QLabel("DTM:")
        self._dtm_lbl.setStyleSheet("QLabel { font-size: 11px; color: #888; }")
        hl.addWidget(self._dtm_lbl)
        lbl = self._dtm_lbl

        self._dtm_combo = QComboBox()
        self._dtm_combo.setStyleSheet(
            "QComboBox { font-size: 11px; background: #2a2a2a; color: #ccc; "
            "border: 1px solid #555; border-radius: 3px; padding: 1px 6px; min-height: 20px; }"
            "QComboBox::drop-down { border: none; }"
            "QComboBox QAbstractItemView { background: #2a2a2a; color: #ccc; "
            "selection-background-color: #1a3a4a; }"
        )
        self._dtm_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        hl.addWidget(self._dtm_combo)

        _dtm_btn_style = (
            "QPushButton { font-size: 11px; padding: 2px 10px; "
            "background: #2a2a2a; color: #aaa; border: 1px solid #555; border-radius: 3px; }"
            "QPushButton:hover { background: #383838; }"
            "QPushButton:disabled { color: #444; border-color: #333; }"
        )

        self._btn_dtm_new = QPushButton("● Nuova")
        self._btn_dtm_new.setStyleSheet(_dtm_btn_style)
        self._btn_dtm_new.setToolTip("Crea una nuova sessione DTM e attivala")
        self._btn_dtm_new.clicked.connect(self._on_new_dtm_session)
        hl.addWidget(self._btn_dtm_new)

        self._btn_dtm_activate = QPushButton("▶ Attiva")
        self._btn_dtm_activate.setStyleSheet(_dtm_btn_style)
        self._btn_dtm_activate.setToolTip("Carica la sessione selezionata e continua l'accumulo (append)")
        self._btn_dtm_activate.clicked.connect(self._on_activate_dtm_session)
        hl.addWidget(self._btn_dtm_activate)

        _del_btn_style = (
            "QPushButton { font-size: 11px; padding: 2px 10px; "
            "background: #2a2a2a; color: #cc4444; border: 1px solid #555; border-radius: 3px; }"
            "QPushButton:hover { background: #3a1a1a; border-color: #cc4444; }"
            "QPushButton:disabled { color: #444; border-color: #333; }"
        )
        self._btn_dtm_delete = QPushButton("✕ Elimina")
        self._btn_dtm_delete.setStyleSheet(_del_btn_style)
        self._btn_dtm_delete.setToolTip("Elimina definitivamente la sessione selezionata")
        self._btn_dtm_delete.setEnabled(False)
        self._btn_dtm_delete.clicked.connect(self._on_delete_dtm_session)
        hl.addWidget(self._btn_dtm_delete)

        self._btn_dtm_pause = QPushButton("⏸ Pausa")
        self._btn_dtm_pause.setStyleSheet(_dtm_btn_style)
        self._btn_dtm_pause.setToolTip("Sospendi l'accumulo DTM senza perdere i dati")
        self._btn_dtm_pause.setEnabled(False)
        self._btn_dtm_pause.setCheckable(True)
        self._btn_dtm_pause.clicked.connect(self._on_toggle_dtm_pause)
        hl.addWidget(self._btn_dtm_pause)

        _export_btn_style = (
            "QPushButton { font-size: 11px; padding: 2px 10px; "
            "background: #1a2a1a; color: #6c6; border: 1px solid #3a5a3a; border-radius: 3px; }"
            "QPushButton:hover { background: #223322; border-color: #5a8a5a; }"
            "QPushButton:disabled { color: #444; border-color: #333; background: #2a2a2a; }"
        )
        self._btn_dtm_export = QPushButton("↓ GeoTIFF")
        self._btn_dtm_export.setStyleSheet(_export_btn_style)
        self._btn_dtm_export.setToolTip("Esporta la sessione DTM selezionata come GeoTIFF georeferenziato")
        self._btn_dtm_export.setEnabled(False)
        self._btn_dtm_export.clicked.connect(self._on_export_dtm_geotiff)
        hl.addWidget(self._btn_dtm_export)

        self._btn_dtm_export_bin = QPushButton("↓ .bin")
        self._btn_dtm_export_bin.setStyleSheet(_export_btn_style)
        self._btn_dtm_export_bin.setToolTip("Salva una copia del file grid.bin della sessione selezionata")
        self._btn_dtm_export_bin.setEnabled(False)
        self._btn_dtm_export_bin.clicked.connect(self._on_export_dtm_bin)
        hl.addWidget(self._btn_dtm_export_bin)

        self._dtm_session_status = QLabel("")
        self._dtm_session_status.setStyleSheet(
            "QLabel { font-size: 11px; color: #666; padding-left: 4px; min-width: 160px; }"
        )
        hl.addWidget(self._dtm_session_status)

        # Populate
        self._refresh_rec_context_combo()
        self._refresh_dtm_sessions()

    def _refresh_rec_context_combo(self) -> None:
        """Populate the recording context combo with preview + all rec_NNN folders."""
        proj = self.mission_manager.active_project
        self._dtm_ctx_combo.blockSignals(True)
        self._dtm_ctx_combo.clear()
        self._dtm_ctx_combo.addItem("— preview —", userData=None)
        if proj is not None:
            for rec in proj.list_recordings():
                label = rec.name
                self._dtm_ctx_combo.addItem(label, userData=rec)
        # Re-select the current context
        target = self._dtm_context_dir
        selected = 0
        for i in range(self._dtm_ctx_combo.count()):
            d = self._dtm_ctx_combo.itemData(i)
            if d is not None and target is not None and d == target:
                selected = i
                break
        self._dtm_ctx_combo.setCurrentIndex(selected)
        self._dtm_ctx_combo.blockSignals(False)

    def _on_dtm_context_changed(self, index: int) -> None:
        """User switched the recording context in the context combo."""
        rec_dir = self._dtm_ctx_combo.itemData(index)
        self._dtm_context_dir = rec_dir  # None = preview
        self._refresh_dtm_sessions()

    def _refresh_dtm_sessions(self) -> None:
        """Populate the DTM combobox from current context (preview or selected rec)."""
        proj = self.mission_manager.active_project
        self._dtm_combo.clear()
        self._btn_dtm_new.setEnabled(proj is not None)
        self._btn_dtm_activate.setEnabled(False)
        self._btn_dtm_delete.setEnabled(False)
        self._btn_dtm_export.setEnabled(False)
        self._btn_dtm_export_bin.setEnabled(False)

        if proj is None:
            self._dtm_session_status.setText("Nessuna missione attiva")
            return

        rec_dir = self._dtm_context_dir
        sessions = proj.list_dtm_sessions(rec_dir)

        if not sessions:
            ctx = f"rec/{rec_dir.name}" if rec_dir else "preview"
            self._dtm_combo.addItem("— nessuna sessione —")
            self._dtm_session_status.setText(f"({ctx})")
        else:
            for s in sessions:
                icon = "●" if s.has_data else "○"
                self._dtm_combo.addItem(f"{icon} {s.display_name}", userData=s)
            self._dtm_combo.setCurrentIndex(len(sessions) - 1)
            self._btn_dtm_activate.setEnabled(True)
            self._btn_dtm_delete.setEnabled(True)
            self._btn_dtm_export.setEnabled(HAS_RASTERIO)
            self._btn_dtm_export_bin.setEnabled(True)
            self._dtm_session_status.setText("")

    def _on_new_dtm_session(self) -> None:
        """Create a new DTM session and immediately activate it."""
        proj = self.mission_manager.active_project
        if proj is None:
            return
        rec_dir = self.mission_manager.active_rec_dir
        session = proj.create_dtm_session(rec_dir)
        self._activate_dtm_session(session, "new")
        self._refresh_dtm_sessions()
        # Re-select the newly created session
        for i in range(self._dtm_combo.count()):
            s = self._dtm_combo.itemData(i)
            if s is not None and s.index == session.index:
                self._dtm_combo.setCurrentIndex(i)
                break

    def _on_activate_dtm_session(self) -> None:
        """Activate (append to) the currently selected DTM session."""
        idx = self._dtm_combo.currentIndex()
        session = self._dtm_combo.itemData(idx)
        if session is None:
            return
        mode = "append" if session.has_data else "new"
        self._activate_dtm_session(session, mode)

    def _activate_dtm_session(self, session, mode: str) -> None:
        """Send NEW_DTM or APPEND_DTM to surveydriver and update status label.
        If the session already has data, also display it immediately via the
        DtmIPCWorker (no dependency on surveydriver being alive)."""
        grid_bin_path = str(session.grid_bin)
        if mode == "new" or not session.has_data:
            self._rec_ctrl.new_dtm_session(grid_bin_path)
            action = "Nuova"
            # Clear any stale overlay on map so we start fresh
            self.map_viewer.remove_dtm()
        else:
            self._rec_ctrl.append_dtm_session(grid_bin_path)
            action = "Append"
            # Display immediately from the existing .bin — surveydriver's forceExport()
            # also sends a notify, but this ensures the map updates even if surveydriver
            # is not running or the notify arrives late.
            if self.dtm_worker and self.dtm_worker.isRunning() and session.has_data:
                self.dtm_worker.load_bin_direct(grid_bin_path)
        self._active_dtm_session = session
        self._dtm_paused = False
        self._btn_dtm_pause.setEnabled(True)
        self._btn_dtm_pause.setChecked(False)
        self._btn_dtm_pause.setText("⏸ Pausa")
        self._btn_dtm_pause.setToolTip("Sospendi l'accumulo DTM senza perdere i dati")
        self._dtm_session_status.setText(f"{action}: {session.display_name}")
        print(f"[MainWindow] DTM session activated ({mode}): {grid_bin_path}")

    def _on_delete_dtm_session(self) -> None:
        """Delete the currently selected DTM session folder after confirmation."""
        import shutil
        idx = self._dtm_combo.currentIndex()
        session = self._dtm_combo.itemData(idx)
        if session is None:
            return

        is_active = (
            self._active_dtm_session is not None
            and self._active_dtm_session.folder == session.folder
        )
        warn = (
            "\n\nATTENZIONE: questa sessione è attualmente attiva — "
            "surveydriver smetterà di scrivere in questa cartella."
            if is_active else ""
        )

        reply = QMessageBox.question(
            self,
            "Elimina sessione DTM",
            f"Eliminare definitivamente '{session.display_name}'?\n"
            f"Cartella: {session.folder}{warn}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            if session.folder.exists():
                shutil.rmtree(session.folder)
            print(f"[MainWindow] DTM session deleted: {session.folder}")
        except Exception as e:
            QMessageBox.warning(self, "Errore", f"Impossibile eliminare la cartella:\n{e}")
            return

        if is_active:
            self._active_dtm_session = None
            self._dtm_paused = False
            self._btn_dtm_pause.setEnabled(False)
            self._btn_dtm_pause.setChecked(False)
            self._btn_dtm_pause.setText("⏸ Pausa")
            self._dtm_session_status.setText("Sessione eliminata")
            self.map_viewer.remove_dtm()

        self._refresh_dtm_sessions()

    def _on_toggle_dtm_pause(self, checked: bool) -> None:
        """Toggle DTM accumulation pause state."""
        if self._active_dtm_session is None:
            return
        self._dtm_paused = checked
        if checked:
            self._rec_ctrl.pause_dtm()
            self._btn_dtm_pause.setText("▶ Riprendi")
            self._btn_dtm_pause.setToolTip("Riprendi l'accumulo DTM")
            self._btn_dtm_pause.setStyleSheet(
                "QPushButton { font-size: 11px; padding: 2px 10px; "
                "background: #3a2a00; color: #ffaa00; border: 1px solid #ffaa00; border-radius: 3px; }"
                "QPushButton:hover { background: #4a3800; }"
            )
            self._dtm_session_status.setText(f"⏸ Pausa — {self._active_dtm_session.display_name}")
        else:
            self._rec_ctrl.resume_dtm()
            self._btn_dtm_pause.setText("⏸ Pausa")
            self._btn_dtm_pause.setToolTip("Sospendi l'accumulo DTM senza perdere i dati")
            self._btn_dtm_pause.setStyleSheet(
                "QPushButton { font-size: 11px; padding: 2px 10px; "
                "background: #2a2a2a; color: #aaa; border: 1px solid #555; border-radius: 3px; }"
                "QPushButton:hover { background: #383838; }"
                "QPushButton:disabled { color: #444; border-color: #333; }"
            )
            self._dtm_session_status.setText(f"▶ Attiva — {self._active_dtm_session.display_name}")

    def _on_export_dtm_geotiff(self) -> None:
        """Export the selected DTM session's grid.bin as a georeferenced GeoTIFF."""
        idx = self._dtm_combo.currentIndex()
        session = self._dtm_combo.itemData(idx)
        if session is None or not session.has_data:
            QMessageBox.warning(self, "Export DTM", "Nessuna sessione DTM con dati da esportare.")
            return

        if not HAS_RASTERIO:
            QMessageBox.warning(self, "Export DTM", "rasterio non disponibile.\nInstalla: pip install rasterio")
            return

        default_path = str(session.folder / f"{session.name}.tif")
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Salva GeoTIFF DTM", default_path, "GeoTIFF (*.tif *.tiff)"
        )
        if not out_path:
            return

        try:
            self._export_bin_to_geotiff(session.grid_bin, out_path)
            QMessageBox.information(
                self, "Export DTM",
                f"GeoTIFF esportato con successo:\n{out_path}"
            )
        except Exception as e:
            QMessageBox.critical(self, "Export DTM", f"Errore durante l'export:\n{e}")

    def _export_bin_to_geotiff(self, bin_path, out_path: str) -> None:
        """Convert a grid.bin file to a georeferenced GeoTIFF (WGS84 / EPSG:4326)."""
        import struct
        import numpy as np
        import rasterio
        from rasterio.transform import from_bounds
        from rasterio.crs import CRS

        _HDR_FMT  = '<IIddffiiII'
        _HDR_SIZE = struct.calcsize(_HDR_FMT)
        _MAGIC    = 0xD7D7D7D7

        with open(bin_path, 'rb') as f:
            raw_hdr = f.read(_HDR_SIZE)
            if len(raw_hdr) < _HDR_SIZE:
                raise ValueError("File .bin troppo corto o corrotto")
            magic, version, origin_lat, origin_lon, dlat, dlon, \
                ix_min, iy_min, width, height = struct.unpack(_HDR_FMT, raw_hdr)
            if magic != _MAGIC or width == 0 or height == 0:
                raise ValueError("Magic number non valido — file .bin corrotto")
            n_cells = width * height
            raw_data = f.read(n_cells * 4)

        grid = np.frombuffer(raw_data, dtype=np.float32).reshape(height, width).copy()

        iy_max = iy_min + int(height) - 1
        ix_max = ix_min + int(width)  - 1
        south = origin_lat + iy_min * float(dlat) - float(dlat) / 2.0
        north = origin_lat + iy_max * float(dlat) + float(dlat) / 2.0
        west  = origin_lon + ix_min * float(dlon) - float(dlon) / 2.0
        east  = origin_lon + ix_max * float(dlon) + float(dlon) / 2.0

        transform = from_bounds(west, south, east, north, width, height)
        crs = CRS.from_epsg(4326)

        # grid row 0 = northernmost → rasterio expects same convention (north-up)
        with rasterio.open(
            out_path, 'w',
            driver='GTiff',
            height=height,
            width=width,
            count=1,
            dtype=np.float32,
            crs=crs,
            transform=transform,
            nodata=float('nan'),
        ) as dst:
            dst.write(grid, 1)

    def _on_export_dtm_bin(self) -> None:
        """Save a copy of the selected DTM session's grid.bin to a user-chosen location."""
        import shutil
        idx = self._dtm_combo.currentIndex()
        session = self._dtm_combo.itemData(idx)
        if session is None or not session.has_data:
            QMessageBox.warning(self, "Export .bin", "Nessuna sessione DTM con dati da esportare.")
            return

        default_path = str(session.folder / f"{session.name}_grid.bin")
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Salva grid.bin DTM", default_path, "DTM Binary (*.bin)"
        )
        if not out_path:
            return

        try:
            shutil.copy2(str(session.grid_bin), out_path)
            QMessageBox.information(
                self, "Export .bin",
                f"File .bin copiato con successo:\n{out_path}"
            )
        except Exception as e:
            QMessageBox.critical(self, "Export .bin", f"Errore durante la copia:\n{e}")

    def _update_mission_ui(self) -> None:
        """Refresh mission bar buttons and status label to match current state."""
        state = self._rec_state
        proj = self.mission_manager.active_project

        if proj is None:
            self._mission_status_lbl.setText("Nessuna missione attiva  —  apri Settings → Missioni")
            self._mission_status_lbl.setStyleSheet(
                "QLabel { font-size: 11px; color: #666; padding-left: 6px; }"
            )
            self._btn_rec_start.setVisible(False)
            self._btn_rec_pause.setVisible(False)
            self._btn_rec_stop.setVisible(False)
            return

        if state == "idle":
            self._mission_status_lbl.setText(f"Missione: {proj.name}  |  In attesa")
            self._mission_status_lbl.setStyleSheet(
                "QLabel { font-size: 11px; color: #aaa; padding-left: 6px; }"
            )
            self._btn_rec_start.setVisible(True)
            self._btn_rec_start.setEnabled(True)
            self._btn_rec_pause.setVisible(False)
            self._btn_rec_stop.setVisible(False)

        elif state == "running":
            base = self.mission_manager.current_part_base()
            fname = base.name if base else "-"
            self._mission_status_lbl.setText(f"Missione: {proj.name}  |  ● REC  {fname}")
            self._mission_status_lbl.setStyleSheet(
                "QLabel { font-size: 11px; color: #ff5555; font-weight: bold; padding-left: 6px; }"
            )
            self._btn_rec_start.setVisible(False)
            self._btn_rec_pause.setVisible(True)
            self._btn_rec_pause.setText("⏸ PAUSA")
            self._btn_rec_stop.setVisible(True)

        elif state == "paused":
            self._mission_status_lbl.setText(f"Missione: {proj.name}  |  ⏸ PAUSA")
            self._mission_status_lbl.setStyleSheet(
                "QLabel { font-size: 11px; color: #e0a000; font-weight: bold; padding-left: 6px; }"
            )
            self._btn_rec_start.setVisible(False)
            self._btn_rec_pause.setVisible(True)
            self._btn_rec_pause.setText("▶ RIPRENDI")
            self._btn_rec_stop.setVisible(True)

    def _on_mission_activated(self, project_dir: str) -> None:
        """Called when user creates or selects a mission from Settings → Missioni."""
        from pathlib import Path
        missions_folder = self.settings.get("missions", "folder", default="C:/Missions")
        self.mission_manager = MissionManager(missions_folder)
        project = self.mission_manager.load_project(Path(project_dir))
        self.mission_manager.set_active_project(project)
        self._rec_state = "idle"
        self._dtm_context_dir = None
        self._active_dtm_session = None
        # Persist active project name so Settings dialog can re-select it on reopen
        self.settings.set("missions", "active_project", value=project.name)
        self.settings.save_settings()
        self._update_mission_ui()
        self._refresh_rec_context_combo()
        self._refresh_dtm_sessions()
        self.status_label.setText(f"Missione: {project.name}")
        # Send lever arms to surveydriver so DTM uses correct georeferencing even pre-REC
        self._send_lever_arms()

    def _on_project_config_changed(self, project_dir: str) -> None:
        """A project's config (e.g. split size) was edited in Settings. If it is the
        active project, reload it in place so the change takes effect live — without
        resetting recording state (unlike _on_mission_activated)."""
        from pathlib import Path
        proj = self.mission_manager.active_project if self.mission_manager else None
        if proj is None:
            return
        try:
            if Path(proj.project_dir) == Path(project_dir):
                proj.reload()
                self.status_label.setText("Dimensione split aggiornata")
        except Exception as e:
            print(f"[MainWindow] project config reload failed: {e}")

    def _send_lever_arms(self) -> None:
        """Send active mission lever arms to surveydriver via control channel."""
        proj = self.mission_manager.active_project
        if proj is None:
            return
        la = proj.lever_arms
        self._rec_ctrl.set_lever_arms(la.x_m, la.y_m, la.z_m)

    def _on_rec_start(self) -> None:
        """Start a new recording session."""
        if self._rec_state != "idle":
            return
        self.mission_manager.start_recording()
        base = self.mission_manager.current_part_base()
        if base:
            self._send_lever_arms()   # ensure correct georef before C++ resets grid
            self._rec_ctrl.start(str(base))
        self._rec_state = "running"
        self._update_mission_ui()
        # Switch context to the new recording folder and auto-create a DTM session
        proj = self.mission_manager.active_project
        rec_dir = self.mission_manager.active_rec_dir
        if proj is not None and rec_dir is not None:
            self._dtm_context_dir = rec_dir
            self._refresh_rec_context_combo()
            session = proj.create_dtm_session(rec_dir)
            self._activate_dtm_session(session, "new")
        self._refresh_dtm_sessions()

    def _on_rec_pause(self) -> None:
        """Toggle pause/resume on the active recording."""
        if self._rec_state == "running":
            self._rec_ctrl.pause()
            self._rec_state = "paused"
        elif self._rec_state == "paused":
            self._rec_ctrl.resume()
            self._rec_state = "running"
        self._update_mission_ui()

    def _on_rec_stop(self) -> None:
        """Stop the active recording and return to idle."""
        if self._rec_state not in ("running", "paused"):
            return
        self._rec_ctrl.stop()
        self.mission_manager.stop_recording()
        self._rec_state = "idle"
        # Keep _dtm_context_dir and _active_dtm_session: DTM accumulation continues
        # after recording stops (surveydriver keeps sending BathySummary). The user
        # can still pause/create new DTM sessions from the last recording folder.
        self._update_mission_ui()
        self._refresh_dtm_sessions()
        self.status_label.setText("Registrazione completata")

    # =========================================================================
    # STDBIN IPC WORKER
    # =========================================================================

    def _launch_surveydriver(self):
        """Launch surveydriver.exe as a subprocess, passing --mqtt-host from settings."""
        if self._surveydriver_proc and self._surveydriver_proc.poll() is None:
            print("[MainWindow] surveydriver already running")
            return

        # Locate surveydriver.exe relative to project root
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        exe = os.path.join(root, "surveydriver", "build", "surveydriver.exe")
        if not os.path.isfile(exe):
            print(f"[MainWindow] surveydriver.exe not found at {exe}")
            return

        cmd = [exe]

        # Pass MQTT host/port if MQTT is enabled in settings
        mqtt_enabled = self.settings.get("mqtt", "enabled", default=False)
        if mqtt_enabled:
            mqtt_host = self.settings.get("mqtt", "host", default="")
            mqtt_port = self.settings.get("mqtt", "port", default=1883)
            if mqtt_host:
                cmd += ["--mqtt-host", mqtt_host, "--mqtt-port", str(mqtt_port)]

        # Pass DTM resolution (default 0.1 m)
        dtm_res = float(self.settings.get("dtm_vis", "resolution_m", default=0.1))
        cmd += ["--dtm-resolution", f"{dtm_res:.3f}"]

        show_console = self.settings.get("stdbin", "show_console", default=True)
        print(f"[MainWindow] Launching surveydriver: {' '.join(cmd)} (console={'on' if show_console else 'off'})")
        if sys.platform == "win32":
            flags = subprocess.CREATE_NEW_CONSOLE if show_console else subprocess.CREATE_NO_WINDOW
        else:
            flags = 0
        self._surveydriver_proc = subprocess.Popen(cmd, creationflags=flags)

    def _start_stdbin_worker(self):
        """Start StdbinIPCWorker to receive NavSummary from surveydriver.exe."""
        if self.stdbin_worker and self.stdbin_worker.isRunning():
            return
        ipc_port = self.settings.get("stdbin", "ipc_port", default=9876)
        self.stdbin_worker = StdbinIPCWorker(ipc_port=int(ipc_port))
        self.stdbin_worker.start()
        print(f"[MainWindow] StdbinIPCWorker started on port {ipc_port}")

    def _start_bathy_worker(self):
        """Start BathyIPCWorker to receive BathySummary from surveydriver.exe."""
        if self.bathy_worker and self.bathy_worker.isRunning():
            return
        self.bathy_worker = BathyIPCWorker(ipc_port=9877)
        self.bathy_worker.start()
        print("[MainWindow] BathyIPCWorker started on port 9877")
        if self.ping_fan_window is not None:
            self.ping_fan_window.set_worker(self.bathy_worker)

    def _start_dtm_worker(self):
        """Start DtmIPCWorker: receives DTM-ready notifications, converts to PNG, updates map."""
        if self.dtm_worker and self.dtm_worker.isRunning():
            return
        self.dtm_worker = DtmIPCWorker(listen_port=9881)
        self.dtm_worker.dtm_ready.connect(self._on_dtm_ready)
        self.dtm_worker.start()
        self._apply_dtm_vis_settings()
        print("[MainWindow] DtmIPCWorker started on port 9881")

    def _on_dtm_ready(self, data_uri: str, bounds: list, vmin: float, vmax: float):
        """Called from DtmIPCWorker when a new live DTM PNG is ready."""
        if self._dtm_enabled:
            self.map_viewer.set_dtm(data_uri, bounds)
            self.map_viewer.set_colorbar(vmin, vmax, self._dtm_gradient_css)

    def _start_truepix_worker(self):
        """Start TruePixIPCWorker to receive TruePixRow from surveydriver.exe."""
        if self.truepix_worker and self.truepix_worker.isRunning():
            return
        self.truepix_worker = TruePixIPCWorker(ipc_port=9878)
        self.truepix_worker.start()
        print("[MainWindow] TruePixIPCWorker started on port 9878")

    def _start_acoustic_worker(self):
        """Start AcousticIPCWorker to receive AcousticImg from surveydriver.exe."""
        if self.acoustic_worker and self.acoustic_worker.isRunning():
            return
        self.acoustic_worker = AcousticIPCWorker(ipc_port=9879)
        self.acoustic_worker.start()
        print("[MainWindow] AcousticIPCWorker started on port 9879")

    def _nav_tick(self):
        """Called every 200 ms (5 Hz). Reads latest STDBIN nav data, updates map and panel."""
        if not self.stdbin_worker:
            return
        nav = self.stdbin_worker.latest()
        if not nav:
            return

        # Heading always comes from STDBIN when available (both USBL and INS mode)
        if nav.get('heading') is not None:
            self.map_viewer.set_drone_heading(nav['heading'])

        use_ins = self.settings.get("mqtt", "use_ins_position", default=False)

        # ── Update INS panel labels ───────────────────────────────────────────
        if use_ins and hasattr(self, '_ins_heading_lbl'):
            h = nav.get('heading')
            r = nav.get('roll')
            p = nav.get('pitch')
            self._ins_heading_lbl.setText(f"Hdg: {h:.2f}°"    if h is not None else "Hdg: -")
            self._ins_roll_lbl.setText(   f"Roll: {r:.2f}°"   if r is not None else "Roll: -")
            self._ins_pitch_lbl.setText(  f"Pitch: {p:.2f}°"  if p is not None else "Pitch: -")

            lat = nav.get('lat')
            lon = nav.get('lon')
            alt = nav.get('alt_m')
            self._ins_lat_lbl.setText(f"Lat: {lat:.7f}°"  if lat is not None else "Lat: -")
            self._ins_lon_lbl.setText(f"Lon: {lon:.7f}°"  if lon is not None else "Lon: -")
            self._ins_alt_lbl.setText(f"Alt: {alt:.2f} m" if alt is not None else "Alt: -")

            depth  = nav.get('depth_m')
            dvlalt = nav.get('dvl_alt_m')
            self._ins_depth_lbl.setText( f"Profondità: {depth:.2f} m"  if depth  is not None else "Profondità: -")
            self._ins_dvlalt_lbl.setText(f"Alt. fondo: {dvlalt:.2f} m" if dvlalt is not None else "Alt. fondo: -")

            # pa200 altimeter from MQTT
            if hasattr(self, '_ins_pa200_lbl') and self.mqtt_worker is not None:
                mqtt_data = self.mqtt_worker.latest()
                pa200 = mqtt_data.get('pa200/range')
                self._ins_pa200_lbl.setText(
                    f"Single Beam pa200: {pa200:.2f} m" if pa200 is not None else "Single Beam pa200: -"
                )

            # Haversine distance vessel ↔ drone
            if (lat is not None and lon is not None and
                    self.last_vessel_data and
                    self.last_vessel_data.get('lat') and self.last_vessel_data.get('lon')):
                dist = self._calculate_distance(
                    self.last_vessel_data['lat'], self.last_vessel_data['lon'], lat, lon)
                self._ins_dist_lbl.setText(f"Dist: {dist:.1f} m")
            else:
                self._ins_dist_lbl.setText("Dist: -")

            # Data source / live status
            if hasattr(self, '_ins_status_lbl'):
                import time as _time
                ts = nav.get('timestamp')
                if ts and (_time.time() - ts) < 2.0:
                    self._ins_status_lbl.setText("● LIVE  |  STDBIN :1886")
                    self._ins_status_lbl.setStyleSheet(
                        "QLabel { font-size: 11px; color: #4CAF50; margin-top: 8px; }"
                    )
                else:
                    self._ins_status_lbl.setText("○ NO SIGNAL  |  STDBIN :1886")
                    self._ins_status_lbl.setStyleSheet(
                        "QLabel { font-size: 11px; color: #e05252; margin-top: 8px; }"
                    )

        # ── Update map drone position (INS mode only) ─────────────────────────
        if not use_ins:
            return

        lat = nav.get('lat')
        lon = nav.get('lon')
        if lat is None or lon is None:
            return

        target_id = None
        if self.db_config:
            usbl_targets = self.db_config.get_usbl_targets()
            if usbl_targets:
                target_id = usbl_targets[0]['id']

        drone_marker = {
            'lat': lat,
            'lon': lon,
            'target_id': target_id,
            'drone_id': target_id,
            'timestamp': nav.get('timestamp'),
        }
        self.map_viewer.update_map(vessel_data=[], drone_data=[drone_marker])

        if self.last_target_data is not None:
            self.last_target_data['lat'] = lat
            self.last_target_data['lon'] = lon
        else:
            self.last_target_data = {'target_id': target_id, 'lat': lat, 'lon': lon}

        self.last_target_timestamp = time.time()

        if self.last_vessel_data:
            self._update_target_panel(self.last_target_data, self.last_vessel_data)

    # =========================================================================
    # STATUS BAR UPDATES
    # =========================================================================

    def update_status(self, status: str):
        """Update status label"""
        self.status_label.setText(status)

    def update_vessel_count(self, count: int):
        """Update vessel count label"""
        self.vessel_label.setText(f"Vessel: {count}")

    def update_drone_count(self, count: int):
        """Update drone count label"""
        self.drone_label.setText(f"Drone: {count}")

    def update_distance(self, distance: float):
        """Update distance label"""
        self.distance_label.setText(f"Distance: {distance:.1f}m")

    # =========================================================================
    # MISSION SETTINGS HELPERS
    # =========================================================================

    def _load_mission_settings_from_config(self):
        """
        Load mission settings from DatabaseConfig and pass to MapViewer.
        Used in LIVE mode when DatabaseWorker is not running.
        """
        if not self.db_config:
            print("[MainWindow] WARNING: No database config available")
            return

        # Build mission settings dict in same format as DatabaseWorker
        mission_settings = {
            'vessels': [],
            'drones': []
        }

        # Get all targets from config
        for target_id, target_info in self.db_config.targets.items():
            # Get devices for this target
            devices = self.db_config.get_devices_for_target(target_id)
            device_list = []
            for device in devices:
                device_list.append({
                    'id': device['id'],
                    'name': device['name'],
                    'type_name': device['type_name'],
                    'position': device.get('position', {'x': 0, 'y': 0, 'z': 0})
                })

            target_data = {
                'id': target_id,
                'name': target_info['name'],
                'type': target_info['type'],
                'type_name': target_info['type_name'],
                'color': target_info.get('color', 'blue'),
                'length': target_info.get('length', 10),
                'width': target_info.get('width', 3),
                'crp': target_info.get('crp', {'x': 0, 'y': 0, 'z': 0}),
                'devices': device_list
            }

            # Add to vessels or drones based on type
            if target_info.get('is_vessel'):
                mission_settings['vessels'].append(target_data)
            else:
                mission_settings['drones'].append(target_data)

        print(f"[MainWindow] Loaded mission settings from config: {len(mission_settings['vessels'])} vessels, {len(mission_settings['drones'])} drones")

        # Pass to map viewer
        self.map_viewer.set_mission_settings(mission_settings)

        # Store for reference
        self.mission_settings = mission_settings

    # =========================================================================
    # DATABASE WORKER SIGNALS
    # =========================================================================

    def on_mission_settings_updated(self, mission_settings):
        """
        Handle mission settings update from database worker.
        This is emitted ONCE at the start and contains all static target information.
        """
        print(f"[MainWindow] Mission settings received: {len(mission_settings.get('vessels', []))} vessels, {len(mission_settings.get('drones', []))} drones")

        # Pass mission settings to map viewer
        self.map_viewer.set_mission_settings(mission_settings)

        # Store for reference
        self.mission_settings = mission_settings

    def on_database_data_updated(self, vessel_data, drone_data):
        """Handle data update from database worker"""
        print(f"[MainWindow] Database data updated: {len(vessel_data)} vessels, {len(drone_data)} drones")

        # Update map with new data
        # Pass ALL vessel data to MapViewer (it will enrich with mission settings)
        vessel_markers = []
        for v in vessel_data:
            lat = v.get('lat')
            lon = v.get('lon')
            # Check if lat/lon are not None (0.0 is valid!)
            if lat is not None and lon is not None:
                # Pass all fields from database - MapViewer will add dimensions from mission settings
                vessel_markers.append({
                    'lat': lat,
                    'lon': lon,
                    'target_id': v.get('target_id'),  # IMPORTANT: needed for dimension lookup
                    'mmsi': v.get('mmsi', v.get('target_id', 'N/A')),
                    'timestamp': v.get('timestamp', 'N/A'),
                    'alt': v.get('alt'),
                    'heading': v.get('heading'),  # IMPORTANT: needed for hull rotation
                    'stime': v.get('stime')
                })

        # Convert drone data (USBL x/y/z) - for now just count them
        # TODO: Convert USBL x/y/z to lat/lon using vessel position
        drone_markers = []

        # Update map
        self.map_viewer.update_map(vessel_data=vessel_markers, drone_data=drone_markers)

        # Update counters
        self.vessel_label.setText(f"Vessel: {len(vessel_markers)}")
        self.drone_label.setText(f"Drone: {len(drone_data)}")

        # Update data panels with latest data
        if vessel_data:
            latest_vessel = vessel_data[-1]  # Get most recent data point
            self.last_vessel_data = latest_vessel
            self.last_vessel_timestamp = time.time()
            self._update_vessel_panel(latest_vessel)

        if drone_data:
            latest_drone = drone_data[-1]  # Get most recent data point
            self.last_target_data = latest_drone
            self.last_target_timestamp = time.time()

            # Calculate distance if we have both vessel and drone data
            if vessel_data:
                latest_vessel = vessel_data[-1]
                self._update_target_panel(latest_drone, latest_vessel)

    def on_database_stats_updated(self, stats):
        """Handle statistics update from database worker"""
        print(f"[MainWindow] Database stats: {stats}")

        # Update status with info
        if 'vessel_count' in stats and 'drone_count' in stats:
            self.status_label.setText(
                f"DB: {stats['vessel_count']} vessels, {stats['drone_count']} drones"
            )

    def on_database_error(self, error_msg):
        """Handle database error"""
        print(f"[MainWindow] Database error: {error_msg}")

        QMessageBox.critical(
            self,
            "Database Error",
            f"An error occurred while reading the database:\n\n{error_msg}"
        )

        # Stop worker
        self.on_stop()

    def on_playback_progress(self, current_time, total_time, progress_percent):
        """Handle playback progress update"""
        # Update status bar with progress
        if progress_percent >= 100:
            self.status_label.setText("Replay complete")
            # Auto-stop when finished
            self.on_stop()
        else:
            self.status_label.setText(f"Replay: {progress_percent:.1f}%")

    # =========================================================================
    # WEBSOCKET WORKER SIGNALS
    # =========================================================================

    def on_websocket_vessel_data(self, data: dict):
        """
        Handle vessel data from WebSocket

        Args:
            data: Dict with keys: latitude, longitude, altitude, roll, pitch, yaw, heading, timestamp_ms, timestamp
                  (latitude/longitude/altitude may be None if GNSS is off)
        """
        has_position = data['latitude'] is not None and data['longitude'] is not None

        if has_position:
            print(f"[MainWindow] WebSocket vessel data: lat={data['latitude']:.6f}, lon={data['longitude']:.6f}, heading={data['heading']:.1f}")

            # Create vessel marker for map (compatible with database format)
            vessel_marker = {
                'lat': data['latitude'],
                'lon': data['longitude'],
                'target_id': data.get('target_id', 3),
                'mmsi': data.get('target_id', 3),
                'timestamp': data['timestamp'],
                'alt': data['altitude'],
                'heading': data['heading'],
                'stime': data['timestamp_ms']
            }

            # Update map with vessel position
            self.map_viewer.update_map(vessel_data=[vessel_marker], drone_data=[])

            # Update counters
            self.vessel_label.setText("Vessel: 1")
        else:
            print(f"[MainWindow] WebSocket attitude data: roll={data['roll']:.2f}, pitch={data['pitch']:.2f}, heading={data['heading']:.1f}")

        # Update vessel panel - convert WebSocket data format to database format
        vessel_data_for_panel = {
            'target_id': data.get('target_id', 3),
            'lat': data['latitude'],
            'lon': data['longitude'],
            'alt': data['altitude'],
            'roll': data['roll'],
            'pitch': data['pitch'],
            'heading': data['heading'],
            'timestamp': data['timestamp']
        }

        self.last_vessel_data = vessel_data_for_panel
        self.last_vessel_timestamp = time.time()
        self._update_vessel_panel(vessel_data_for_panel)

    def on_websocket_drone_data(self, data: dict):
        """
        Handle drone USBL data from WebSocket.

        Args:
            data: Dict with keys: target_id, latitude, longitude, altitude (absolute from geod),
                  x, y, z (relative meters), timestamp
                  The USBL system already provides absolute coordinates in 'geod'
        """
        # Check if we have valid drone position data (absolute coordinates from geod)
        drone_lat = data.get('latitude')
        drone_lon = data.get('longitude')

        if drone_lat is None or drone_lon is None:
            print(f"[MainWindow] Drone {data['target_id']} data received but no valid position")
            return

        # Log position info
        x_str = f"{data['x']:.2f}" if data.get('x') is not None else "N/A"
        y_str = f"{data['y']:.2f}" if data.get('y') is not None else "N/A"
        z_str = f"{data['z']:.2f}" if data.get('z') is not None else "N/A"
        print(f"[MainWindow] Drone {data['target_id']}: absolute=({drone_lat:.6f}, {drone_lon:.6f}), relative=({x_str}, {y_str}, {z_str}m)")

        # Create drone marker for map
        drone_marker = {
            'lat': drone_lat,
            'lon': drone_lon,
            'target_id': data['target_id'],
            'drone_id': data['target_id'],
            'depth': data.get('z'),
            'altitude': data.get('altitude'),
            'timestamp': data['timestamp'],
            'x': data.get('x'),
            'y': data.get('y'),
            'z': data.get('z'),
            'roll': data.get('roll'),
            'pitch': data.get('pitch'),
            'yaw': data.get('yaw')
        }

        # Check if INS position is active (overrides USBL for map)
        use_ins = self.settings.get("mqtt", "use_ins_position", default=False)
        mqtt_enabled = self.settings.get("mqtt", "enabled", default=False)
        ins_active = mqtt_enabled and use_ins

        # Update map with USBL drone position only if INS is not active
        if not ins_active:
            self.map_viewer.update_map(vessel_data=[], drone_data=[drone_marker])

        # Update drone counter
        self.drone_label.setText(f"Drone: {data['target_id']}")

        # When INS is active, use STDBIN lat/lon for panel; otherwise use USBL
        if ins_active and self.stdbin_worker is not None:
            _nav = self.stdbin_worker.latest()
            panel_lat = _nav.get('lat') or drone_lat
            panel_lon = _nav.get('lon') or drone_lon
        else:
            panel_lat = drone_lat
            panel_lon = drone_lon

        # Update target panel with drone data (include all USBL info)
        drone_data_for_panel = {
            'target_id': data['target_id'],
            # Geodetic coordinates (INS if active, else USBL)
            'lat': panel_lat,
            'lon': panel_lon,
            'altitude': data.get('altitude'),
            # XYZ raw (meters)
            'xyz_x': data.get('xyz_x'),
            'xyz_y': data.get('xyz_y'),
            'xyz_z': data.get('xyz_z'),
            # NED offsets (meters)
            'ned_n': data.get('ned_n'),
            'ned_e': data.get('ned_e'),
            'ned_d': data.get('ned_d'),
            # XYD / depth
            'x': data.get('x'),
            'y': data.get('y'),
            'z': data.get('z'),
            'depth': data.get('z'),
            # Signal quality
            'rssi': data.get('rssi'),
            'integrity': data.get('integrity'),
            'accuracy': data.get('accuracy'),
            # Attitude
            'roll': data.get('roll'),
            'pitch': data.get('pitch'),
            'yaw': data.get('yaw'),
            'timestamp': data['timestamp']
        }

        self.last_target_data = drone_data_for_panel
        self.last_target_timestamp = time.time()

        # Update target panel if vessel data is available for distance calculation
        if self.last_vessel_data:
            self._update_target_panel(drone_data_for_panel, self.last_vessel_data)

    def on_websocket_status(self, status: str):
        """Handle WebSocket connection status"""
        print(f"[MainWindow] WebSocket status: {status}")

        if status == "connected":
            self.status_label.setText("Live Monitoring (WebSocket Connected)")
        elif status == "connecting":
            self.status_label.setText("Connecting to WebSocket...")
        elif status == "disconnected":
            self.status_label.setText("WebSocket Disconnected (reconnecting...)")
        elif status == "error":
            self.status_label.setText("WebSocket Error (reconnecting...)")

    def on_websocket_error(self, error: str):
        """Handle WebSocket error"""
        print(f"[MainWindow] WebSocket error: {error}")

        # Show warning but don't stop (worker will auto-reconnect)
        # Only show critical errors
        if "Connection refused" in error:
            QMessageBox.warning(
                self,
                "WebSocket Connection Error",
                f"Cannot connect to SINAPS WebSocket:\n\n{error}\n\n"
                "Make sure SINAPS is running on localhost:10005.\n"
                "The system will keep trying to reconnect."
            )

    def on_websocket_state(self, device_id: int, state: str):
        """
        Handle WebSocket STATE messages for sensor LED updates and status tracking

        Args:
            device_id: Device ID from WebSocket (e.g., 2=GNSS, 3=AHRS, 4=USBL)
            state: State string (e.g., "blink-green", "online", "offline")
        """
        print(f"[MainWindow] STATE received: device_id={device_id}, state={state}")
        print(f"[MainWindow] LED IDs - GNSS:{self.gnss_device_id}, AHRS:{self.ahrs_device_id}, USBL:{self.usbl_device_id}")

        # Determine if sensor is online/offline based on state
        # Green or yellow = online, red or offline = offline
        if "green" in state.lower() or "yellow" in state.lower():
            self.sensor_status[device_id] = "online"
        else:
            self.sensor_status[device_id] = "offline"

        # Update the appropriate LED with the state from WebSocket
        # The LED will handle parsing "blink-green", "offline", etc.
        if device_id == self.gnss_device_id and self.gnss_led:
            print(f"[MainWindow] Updating GNSS LED with state: {state}")
            self.gnss_led.set_state(state)
        elif device_id == self.ahrs_device_id and self.ahrs_led:
            print(f"[MainWindow] Updating AHRS LED with state: {state}")
            self.ahrs_led.set_state(state)
        elif device_id == self.usbl_device_id and self.usbl_led:
            print(f"[MainWindow] Updating USBL LED with state: {state}")
            self.usbl_led.set_state(state)
        else:
            print(f"[MainWindow] No matching LED found for device_id={device_id}")

        # Force refresh of vessel panel to update fields based on new sensor status
        if self.last_vessel_data:
            self._update_vessel_panel(self.last_vessel_data)

    def on_websocket_einfo(self, device_id: int, einfo_data: dict):
        """
        Handle WebSocket EINFO messages for GPS fix type display

        Args:
            device_id: Device ID from WebSocket
            einfo_data: Dictionary containing fix_type and other info
        """
        print(f"[MainWindow] EINFO received: device_id={device_id}, data={einfo_data}")

        # EINFO messages contain fix_type - could come from GNSS or AHRS
        if "fix_type" in einfo_data:
            fix_type = einfo_data.get("fix_type", 0)
            print(f"[MainWindow] Updating Fix Type to {fix_type} from device {device_id}")
            # Update the fixTypeLabel in the UI
            self.ui.fixTypeLabel.setText(f"Fix Type: {fix_type}")

    # =========================================================================
    # DATA PANEL UPDATES
    # =========================================================================

    def _reset_sensors_panel(self):
        """
        Reset sensor panel by removing existing LED widgets.
        Called when database config changes to allow reinitialization.
        """
        # Remove GNSS LED
        if self.gnss_led is not None:
            self.gnss_led.setParent(None)
            self.gnss_led.deleteLater()
            self.gnss_led = None
            self.gnss_device_id = None

        # Remove AHRS LED
        if self.ahrs_led is not None:
            self.ahrs_led.setParent(None)
            self.ahrs_led.deleteLater()
            self.ahrs_led = None
            self.ahrs_device_id = None

        # Remove USBL LED
        if self.usbl_led is not None:
            self.usbl_led.setParent(None)
            self.usbl_led.deleteLater()
            self.usbl_led = None
            self.usbl_device_id = None

        # Reset resolved attitude source devices (no LEDs of their own)
        self.hdg_device_id = None
        self.vrs_device_id = None

        # Reset sensor status
        self.sensor_status = {}

        print("[MainWindow] Sensor panel reset complete")

    def _initialize_sensors_panel(self):
        """
        Initialize sensor LED indicators inline with existing labels.
        Adds LED indicators next to GNSS, AHRS, and USBL sensor names.
        """
        if not self.db_config:
            print("[MainWindow] Cannot initialize sensor LEDs: No database config")
            return

        # Reset existing LEDs if database changed
        if self.gnss_led is not None or self.ahrs_led is not None or self.usbl_led is not None:
            print("[MainWindow] Resetting sensor LEDs for new database config")
            self._reset_sensors_panel()

        try:
            # Get vessel and devices
            vessels = self.db_config.get_vessel_targets()
            if not vessels:
                return

            vessel = vessels[0]
            vessel_id = vessel['id']
            devices = self.db_config.get_devices_for_target(vessel_id)

            # Find device IDs by name pattern
            for device in devices:
                device_name = device['name'].lower()
                device_id = device['id']

                if 'gnss' in device_name:
                    self.gnss_device_id = device_id
                    # Add LED to positionHeader layout
                    self.gnss_led = SensorLED(device_id)
                    self._add_led_to_label(self.ui.positionHeader, self.gnss_led)
                    print(f"[MainWindow] Created GNSS LED for device {device_id}")

                elif 'ahrs' in device_name:
                    self.ahrs_device_id = device_id
                    # Add LED to attitudeHeader layout
                    self.ahrs_led = SensorLED(device_id)
                    self._add_led_to_label(self.ui.attitudeHeader, self.ahrs_led)
                    print(f"[MainWindow] Created AHRS LED for device {device_id}")

                elif 'usbl' in device_name:
                    self.usbl_device_id = device_id
                    # Add LED to positionHeader_target layout
                    self.usbl_led = SensorLED(device_id)
                    self._add_led_to_label(self.ui.positionHeader_target, self.usbl_led)
                    print(f"[MainWindow] Created USBL LED for device {device_id}")

            # Resolve attitude source devices from the SiNAPS sensor config.
            # Heading ('hdg') and roll/pitch ('vrs') may come from DIFFERENT
            # instruments (e.g. the Trimble GNSS provides heading while an AHRS
            # provides roll/pitch). We gate each field on the device that actually
            # produces it — so the display adapts to whatever instruments the
            # mission has configured, instead of assuming a single "AHRS".
            hdg_sensor = self.db_config.get_target_sensor_by_type(vessel_id, 'hdg')
            self.hdg_device_id = hdg_sensor['device_id'] if hdg_sensor else None
            vrs_sensor = self.db_config.get_target_sensor_by_type(vessel_id, 'vrs')
            self.vrs_device_id = vrs_sensor['device_id'] if vrs_sensor else None

            print(f"[MainWindow] Sensor LEDs initialized - GNSS: {self.gnss_device_id}, AHRS: {self.ahrs_device_id}, USBL: {self.usbl_device_id}")
            print(f"[MainWindow] Attitude sources - heading dev: {self.hdg_device_id} "
                  f"({hdg_sensor['device_name'] if hdg_sensor else 'n/a'}), "
                  f"roll/pitch dev: {self.vrs_device_id} "
                  f"({vrs_sensor['device_name'] if vrs_sensor else 'n/a'})")

        except Exception as e:
            print(f"[MainWindow] Error initializing sensor LEDs: {e}")
            import traceback
            traceback.print_exc()

    def _add_led_to_label(self, label_widget, led_widget):
        """
        Add LED widget after a label text by appending to the label text
        and positioning the LED as a child widget

        Args:
            label_widget: The QLabel to add LED to
            led_widget: The LED widget to add
        """
        from PySide6.QtGui import QFontMetrics
        from PySide6.QtCore import QTimer

        print(f"[MainWindow] _add_led_to_label called for label: {label_widget.objectName()}")

        # Set LED as child of the label widget
        led_widget.setParent(label_widget)

        # Store reference to label for positioning
        led_widget.label_ref = label_widget

        def position_led():
            """Position LED after label is fully rendered"""
            # Calculate position after the text
            font_metrics = QFontMetrics(label_widget.font())
            text_width = font_metrics.horizontalAdvance(label_widget.text())
            text_height = font_metrics.height()
            ascent = font_metrics.ascent()
            indent = label_widget.indent()

            # Use ascent for LED size (better visual alignment with capital letters)
            led_size = int(ascent * 0.75)  # 75% of ascent for good visual balance
            led_widget.setFixedSize(led_size, led_size)

            # Get label's actual height
            label_height = label_widget.height()

            # Position LED after text with some spacing
            x_pos = indent + text_width + 8  # 8px spacing after text
            # Align LED center with text baseline using ascent
            # LED should align with the middle of capital letters
            y_pos = (label_height - text_height) // 2 + (ascent - led_size) // 2

            led_widget.move(x_pos, y_pos)
            led_widget.show()
            led_widget.raise_()  # Bring to front

            print(f"[MainWindow] LED sized to {led_size}x{led_size} (ascent: {ascent}, height: {text_height}) positioned at ({x_pos}, {y_pos}) in {label_widget.objectName()}")

        # Use QTimer to position after widget is fully rendered
        QTimer.singleShot(100, position_led)

    def _initialize_vessel_panel(self, vessel_info: dict):
        """
        Initialize the vessel data panel with information from database config.

        Args:
            vessel_info: Dictionary with vessel configuration (from DatabaseConfig)
        """
        vessel_name = vessel_info.get('name', 'Unknown Vessel')
        vessel_id = vessel_info.get('id', 'N/A')

        print(f"[MainWindow] Initializing vessel panel: {vessel_name} (ID: {vessel_id})")

        # Set vessel name
        self.ui.vesselNameLabel.setText(f"{vessel_name}")

        # Get sensor names from config
        if self.db_config:
            # Get AHRS sensor name
            ahrs_sensor = self.db_config.get_target_sensor_by_type(vessel_id, 'vrs')
            if ahrs_sensor:
                self.ui.attitudeHeader.setText(ahrs_sensor['device_name'])
            else:
                self.ui.attitudeHeader.setText("AHRS")

            # Get GNSS sensor name
            gnss_sensor = self.db_config.get_target_sensor_by_type(vessel_id, 'gnss')
            if gnss_sensor:
                self.ui.positionHeader.setText(f"{gnss_sensor['device_name']}")
            else:
                self.ui.positionHeader.setText("Position (GNSS)")

        # Set waiting status for data fields
        self.ui.timestampLabel.setText("Waiting for data...")
        self.ui.latitudeLabel.setText("Latitude: -")
        self.ui.longitudeLabel.setText("Longitude: -")
        self.ui.altitudeLabel.setText("Altitude: -")
        self.ui.rollLabel.setText("Roll: -")
        self.ui.pitchLabel.setText("Pitch: -")
        self.ui.headingLabel.setText("Heading: -")

    def _initialize_target_panel(self, target_info: dict):
        """
        Initialize the target/USBL data panel with information from database config.

        Args:
            target_info: Dictionary with target configuration (from DatabaseConfig)
        """
        target_name = target_info.get('name', 'Unknown Target')
        target_id = target_info.get('id', 'N/A')

        print(f"[MainWindow] Initializing target panel: {target_name} (ID: {target_id})")

        # Set target name
        self.ui.TargetNameLabel.setText(target_name)

        # Set waiting status for data fields
        self.ui.timestampLabel_target.setText("Waiting for data...")
        self.ui.latitudeLabel_2.setText("Distance: -")
        self.ui.altitudeLabel_2.setText("Depth: -")

    def _update_vessel_panel(self, vessel_data: dict):
        """
        Update the vessel data panel with latest sensor data.

        Args:
            vessel_data: Dictionary with vessel sensor data
        """
        # Get vessel name from database config
        target_id = vessel_data.get('target_id')
        vessel_name = "Unknown"

        if self.db_config and target_id:
            target_info = self.db_config.get_target_by_id(target_id)
            if target_info:
                vessel_name = target_info.get('name', f'Vessel {target_id}')

        print(f"[MainWindow] Updating vessel panel: {vessel_name} (ID: {target_id})")

        self.ui.vesselNameLabel.setText(f"{vessel_name}")

        # Update position data (from GNSS)
        # Check if GNSS sensor is online
        gnss_online = self.sensor_status.get(self.gnss_device_id) == "online"

        lat = vessel_data.get('lat')
        lon = vessel_data.get('lon')
        alt = vessel_data.get('alt')

        if gnss_online and lat is not None:
            self.ui.latitudeLabel.setText(f"Lat: {lat:.6f}°")
        else:
            self.ui.latitudeLabel.setText("Latitude: -")

        if gnss_online and lon is not None:
            self.ui.longitudeLabel.setText(f"Lon: {lon:.6f}°")
        else:
            self.ui.longitudeLabel.setText("Longitude: -")

        if gnss_online and alt is not None:
            self.ui.altitudeLabel.setText(f"Alt: {alt:.2f} m")
        else:
            self.ui.altitudeLabel.setText("Altitude: -")

        # Update attitude data. Roll/pitch and heading can come from DIFFERENT
        # instruments (e.g. roll/pitch from an AHRS, heading from the Trimble GNSS),
        # so gate each on the device that actually provides it per the SiNAPS config.
        # Fall back to the legacy AHRS device when a specific source isn't resolved.
        ahrs_online = self.sensor_status.get(self.ahrs_device_id) == "online"
        vrs_online = (self.sensor_status.get(self.vrs_device_id) == "online"
                      if self.vrs_device_id is not None else ahrs_online)
        hdg_online = (self.sensor_status.get(self.hdg_device_id) == "online"
                      if self.hdg_device_id is not None else ahrs_online)

        roll = vessel_data.get('roll')
        pitch = vessel_data.get('pitch')
        heading = vessel_data.get('heading')

        if vrs_online and roll is not None:
            self.ui.rollLabel.setText(f"Roll: {roll:.2f}°")
        else:
            self.ui.rollLabel.setText("Roll: -")

        if vrs_online and pitch is not None:
            self.ui.pitchLabel.setText(f"Pitch: {pitch:.2f}°")
        else:
            self.ui.pitchLabel.setText("Pitch: -")

        if hdg_online and heading is not None:
            self.ui.headingLabel.setText(f"Hdg: {heading:.2f}°")
        else:
            self.ui.headingLabel.setText("Heading: -")

    def _update_target_panel(self, target_data: dict, vessel_data: dict):
        """
        Update the target/USBL data panel with latest data.

        Args:
            target_data: Dictionary with target/drone USBL data
            vessel_data: Dictionary with vessel data (for distance calculation)
        """
        # Get target name from database config
        target_id = target_data.get('target_id')
        target_name = "Unknown Target"

        if self.db_config and target_id:
            target_info = self.db_config.get_target_by_id(target_id)
            if target_info:
                target_name = target_info.get('name', f'Target {target_id}')

        self.ui.TargetNameLabel.setText(f"{target_name}")

        # Geo Coordinates
        target_lat = target_data.get('lat')
        target_lon = target_data.get('lon')
        target_alt = target_data.get('altitude')

        if target_lat is not None and target_lon is not None:
            lat_str = f"{abs(target_lat):.5f}°{'N' if target_lat >= 0 else 'S'}"
            lon_str = f"{abs(target_lon):.5f}°{'E' if target_lon >= 0 else 'W'}"
            alt_str = f"{target_alt:.1f} m" if target_alt is not None else "-"
            self.ui.geoCoordLabel.setText(f"Lat: {lat_str}\nLon: {lon_str}\nAlt: {alt_str}")
        else:
            self.ui.geoCoordLabel.setText("Lat: -  Lon: -  Alt: -")

        # Calculate distance between vessel and target
        vessel_lat = vessel_data.get('lat')
        vessel_lon = vessel_data.get('lon')

        if all(v is not None for v in [vessel_lat, vessel_lon, target_lat, target_lon]):
            distance = self._calculate_distance(vessel_lat, vessel_lon, target_lat, target_lon)
            self.ui.latitudeLabel_2.setText(f"Distance: {distance:.2f} m")
        else:
            self.ui.latitudeLabel_2.setText("Distance: -")

        # Update depth
        depth = target_data.get('depth')
        if depth is not None:
            self.ui.altitudeLabel_2.setText(f"Depth: {depth:.2f} m")
        else:
            self.ui.altitudeLabel_2.setText("Depth: -")

        # XYZ coordinates
        xyz_x = target_data.get('xyz_x')
        xyz_y = target_data.get('xyz_y')
        xyz_z = target_data.get('xyz_z')
        if xyz_x is not None and xyz_y is not None and xyz_z is not None:
            self.ui.xyzLabel.setText(f"X: {xyz_x:.1f} m  Y: {xyz_y:.1f} m  Z: {xyz_z:.1f} m")
        else:
            self.ui.xyzLabel.setText("X: -  Y: -  Z: -")

        # NED coordinates
        ned_n = target_data.get('ned_n')
        ned_e = target_data.get('ned_e')
        ned_d = target_data.get('ned_d')
        if ned_n is not None and ned_e is not None and ned_d is not None:
            self.ui.nedLabel.setText(f"N: {ned_n:.1f} m  E: {ned_e:.1f} m  D: {ned_d:.1f} m")
        else:
            self.ui.nedLabel.setText("N: -  E: -  D: -")

        # Signal quality
        rssi = target_data.get('rssi')
        if rssi is not None:
            self.ui.rssiLabel.setText(f"RSSI: {rssi} dB")
        else:
            self.ui.rssiLabel.setText("RSSI: -")

        integrity = target_data.get('integrity')
        if integrity is not None:
            self.ui.integrityLabel.setText(f"Integrity: {integrity}")
        else:
            self.ui.integrityLabel.setText("Integrity: -")

        accuracy = target_data.get('accuracy')
        if accuracy is not None:
            self.ui.accuracyLabel.setText(f"Accuracy: {accuracy:.3f} m")
        else:
            self.ui.accuracyLabel.setText("Accuracy: -")

    def _calculate_distance(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """
        Calculate distance between two lat/lon points using Haversine formula.

        Args:
            lat1, lon1: First point coordinates
            lat2, lon2: Second point coordinates

        Returns:
            Distance in meters
        """
        R = 6371000  # Earth radius in meters

        phi1 = math.radians(lat1)
        phi2 = math.radians(lat2)
        delta_phi = math.radians(lat2 - lat1)
        delta_lambda = math.radians(lon2 - lon1)

        a = math.sin(delta_phi/2)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda/2)**2
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

        return R * c

    def _update_elapsed_times(self):
        """
        Update the 'seconds since last update' labels.
        Called every second by QTimer.
        """
        # Update vessel timestamp label
        if self.last_vessel_timestamp:
            elapsed = int(time.time() - self.last_vessel_timestamp)
            self.ui.timestampLabel.setText(f"Last update: {elapsed}s ago")

        # Update target timestamp label
        if self.last_target_timestamp:
            elapsed = int(time.time() - self.last_target_timestamp)
            self.ui.timestampLabel_target.setText(f"Last update: {elapsed}s ago")

        # Live recording file sizes + auto-split
        self._update_rec_size()

    def _update_rec_size(self):
        """Show live sizes of the current recording part in the mission bar, and
        auto-split to a new part when the part's total size reaches max_size_mb.

        Sizes are read straight from disk (os.path.getsize), so they reflect what
        is actually flushed — the honest on-disk size, not an internal counter."""
        if self._rec_state not in ("running", "paused"):
            if self._rec_size_lbl.text():
                self._rec_size_lbl.setText("")
            return

        base = self.mission_manager.current_part_base()
        if base is None:
            return

        def _sz(path: str) -> int:
            try:
                return os.path.getsize(path)
            except OSError:
                return 0   # file not created yet / just rolled

        raw_b = _sz(str(base) + ".raw")
        h5_b  = _sz(str(base) + ".h5")
        wc_b  = _sz(str(base) + "_wc.raw")
        # The three files of one part roll together (same time window), so we cap
        # the LARGEST of them: this guarantees no single file exceeds the
        # threshold. The others in that part are smaller — unavoidable, since they
        # grow at different rates but must split at the same instant.
        biggest = max(raw_b, h5_b, wc_b)

        def _fmt(n: int) -> str:
            mb = n / (1024 * 1024)
            return f"{mb/1024:.2f} GB" if mb >= 1024 else f"{mb:.0f} MB"

        part_n = base.name.split("_")[1] if "_" in base.name else "?"
        parts = [f"parte {part_n}", f"raw {_fmt(raw_b)}", f"h5 {_fmt(h5_b)}"]
        if wc_b > 0:
            parts.append(f"wc {_fmt(wc_b)}")
        self._rec_size_lbl.setText("  ·  ".join(parts))

        # Auto-split by size — only while actively running (never while paused).
        if self._rec_state != "running":
            return
        proj = self.mission_manager.active_project
        if proj is None:
            return
        max_mb = proj.max_size_mb
        if max_mb and biggest >= max_mb * 1024 * 1024:
            new_base = self.mission_manager.next_part()
            self._rec_ctrl.split(str(new_base))
            self.status_label.setText(
                f"Split automatico → {new_base.name}  (nessun file oltre {max_mb} MB)"
            )

    def closeEvent(self, event):
        """Handle window close event"""

        # Stop database worker if running
        if self.db_worker and self.db_worker.isRunning():
            print("[MainWindow] Stopping database worker...")
            self.db_worker.stop()

        # Stop every orthomosaic tile server
        if self.ortho_layers:
            print(f"[MainWindow] Stopping {len(self.ortho_layers)} ortho tile server(s)...")
            for lyr in self.ortho_layers.values():
                try:
                    lyr["server"].stop()
                except Exception:
                    pass
            self.ortho_layers.clear()
        if self.tile_server:
            self.tile_server.stop()
            self.tile_server = None

        # Stop DTM worker
        if self.dtm_worker and self.dtm_worker.isRunning():
            self.dtm_worker.stop()

        # Stop surveydriver subprocess if we launched it
        if self._surveydriver_proc and self._surveydriver_proc.poll() is None:
            print("[MainWindow] Terminating surveydriver...")
            self._surveydriver_proc.terminate()
            try:
                self._surveydriver_proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._surveydriver_proc.kill()

        # Close floating display windows
        for win in (self.ping_fan_window, self.sidescan_window, self.acoustic_window):
            if win is not None:
                win.close()

        # Save window settings
        self._save_window_settings()

        # Accept close
        event.accept()

        print("[MainWindow] Closed")


# =============================================================================
# STANDALONE TEST
# =============================================================================

if __name__ == "__main__":
    import sys
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)

    # Create settings manager
    settings = SettingsManager("config/config.json")

    # Create and show main window
    window = MainWindow(settings)
    window.show()

    sys.exit(app.exec())
