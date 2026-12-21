"""
Settings Panel Widget
Integrates UI with SettingsManager for configuration management
"""

from pathlib import Path
from PySide6.QtWidgets import (QWidget, QFileDialog, QMessageBox, QGroupBox,
                                QFormLayout, QPushButton, QSpinBox, QDoubleSpinBox,
                                QLabel)
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog

from .settings_panel_ui import Ui_SettingsPanel
from src.core.settings_manager import SettingsManager


class SettingsPanel(QWidget):
    """
    Settings panel widget with full integration to SettingsManager.

    Signals:
        settingsChanged: Emitted when settings are applied
        databaseChanged: Emitted when database path changes
        droneTrailStyleChanged: Emitted when drone trail style changes
    """

    settingsChanged = Signal()
    databaseChanged = Signal(str)  # emits new db path
    droneTrailStyleChanged = Signal(str)  # emits style: 'points', 'line', 'both'
    trailOptionsChanged = Signal()        # emits when any trail appearance option changes

    def __init__(self, settings_manager: SettingsManager, parent=None):
        """
        Initialize settings panel.

        Args:
            settings_manager: SettingsManager instance
            parent: Parent widget
        """
        super().__init__(parent)

        # Setup UI from generated file
        self.ui = Ui_SettingsPanel()
        self.ui.setupUi(self)

        # Store settings manager
        self.settings = settings_manager

        # Connect all signals to slots
        self._connect_signals()

        # Build programmatic trail options section
        self._build_trail_options_group()

        # Load current settings into UI
        self.load_settings_to_ui()

        print("[SettingsPanel] Initialized")

    def _connect_signals(self):
        """Connect UI signals to handler methods"""

        # Database section
        self.ui.btn_browse_db.clicked.connect(self.on_browse_database)
        self.ui.comboBox_recent_dbs.currentTextChanged.connect(self.on_recent_db_selected)

        # Drone trail style - immediate update (user-initiated changes only, not load)
        self.ui.comboBox_drone_trail_style.currentIndexChanged.connect(self.on_drone_trail_style_changed)

        # MQTT section - enable/disable fields based on checkbox
        self.ui.checkBox_mqtt_enabled.toggled.connect(self._on_mqtt_enabled_toggled)

        # Hide deprecated/unused sections
        self.ui.groupBox_websocket.setVisible(False)
        self.ui.groupBox_csv_export.setVisible(False)
        self.ui.groupBox_update.setVisible(False)
        self.ui.groupBox_playback.setVisible(False)
        # Max points vessel/drone: trail is now unbounded (v1.6)
        self.ui.label_max_vessel.setVisible(False)
        self.ui.spinBox_max_vessel.setVisible(False)
        self.ui.label_max_drone.setVisible(False)
        self.ui.spinBox_max_drone.setVisible(False)

        # btn_apply_settings and btn_reset_defaults have been moved to SettingsDialog

    # =========================================================================
    # TRAIL OPTIONS — programmatic group box
    # =========================================================================

    def _build_trail_options_group(self):
        """Build the trail appearance options section programmatically."""
        from PySide6.QtGui import QFont

        group = QGroupBox("Stile Traiettorie")
        f = QFont()
        f.setBold(True)
        group.setFont(f)

        layout = QFormLayout(group)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setHorizontalSpacing(10)
        layout.setVerticalSpacing(8)
        layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)

        section_style = "font-weight: bold; padding-top: 4px;"

        # — DRONE —
        lbl_d = QLabel("— Drone —")
        lbl_d.setStyleSheet(section_style)
        layout.addRow(lbl_d)

        self._drone_color_btn = self._make_color_btn("drone_color", "#cc0000")
        layout.addRow("Colore:", self._drone_color_btn)

        self._drone_line_weight = self._make_int_spin("drone_line_weight", 2, 1, 10, " px")
        layout.addRow("Spessore linea:", self._drone_line_weight)

        self._drone_point_radius = self._make_int_spin("drone_point_radius", 3, 1, 20, " px")
        layout.addRow("Dim. punti:", self._drone_point_radius)

        self._drone_opacity = self._make_float_spin("drone_opacity", 0.8)
        layout.addRow("Opacità:", self._drone_opacity)

        self._drone_marker_color_btn = self._make_color_btn("drone_marker_color", "#cc0000")
        layout.addRow("Colore indicatore:", self._drone_marker_color_btn)

        # — VESSEL —
        lbl_v = QLabel("— Vessel —")
        lbl_v.setStyleSheet(section_style)
        layout.addRow(lbl_v)

        self._vessel_color_btn = self._make_color_btn("vessel_color", "#0066cc")
        layout.addRow("Colore:", self._vessel_color_btn)

        self._vessel_line_weight = self._make_int_spin("vessel_line_weight", 2, 1, 10, " px")
        layout.addRow("Spessore linea:", self._vessel_line_weight)

        self._vessel_opacity = self._make_float_spin("vessel_opacity", 0.7)
        layout.addRow("Opacità:", self._vessel_opacity)

        self._vessel_marker_color_btn = self._make_color_btn("vessel_marker_color", "#0066cc")
        layout.addRow("Colore indicatore:", self._vessel_marker_color_btn)

        # Store the group — it will be inserted into the Aspetto tab by SettingsDialog
        self._trail_group = group

    def _make_color_btn(self, key: str, default: str) -> QPushButton:
        color = self.settings.get("trail", key, default=default)
        btn = QPushButton()
        btn.setFixedSize(70, 24)
        btn.setStyleSheet(f"background-color: {color}; border: 1px solid #666;")
        btn.clicked.connect(lambda: self._pick_color(btn, key))
        return btn

    def _make_int_spin(self, key: str, default: int, lo: int, hi: int, suffix: str) -> QSpinBox:
        sp = QSpinBox()
        sp.setRange(lo, hi)
        sp.setValue(self.settings.get("trail", key, default=default))
        sp.setSuffix(suffix)
        sp.setFixedWidth(90)
        sp.valueChanged.connect(lambda v: self._trail_option_changed(key, v))
        return sp

    def _make_float_spin(self, key: str, default: float) -> QDoubleSpinBox:
        sp = QDoubleSpinBox()
        sp.setRange(0.1, 1.0)
        sp.setSingleStep(0.1)
        sp.setDecimals(1)
        sp.setValue(self.settings.get("trail", key, default=default))
        sp.setFixedWidth(90)
        sp.valueChanged.connect(lambda v: self._trail_option_changed(key, v))
        return sp

    def _pick_color(self, btn: QPushButton, key: str):
        current = self.settings.get("trail", key, default="#ffffff")
        color = QColorDialog.getColor(QColor(current), self, "Scegli colore")
        if color.isValid():
            hex_color = color.name()
            btn.setStyleSheet(f"background-color: {hex_color}; border: 1px solid #666;")
            self._trail_option_changed(key, hex_color)

    @property
    def trail_options_widget(self) -> QGroupBox:
        """Return the trail options group box (hosted in the Aspetto tab)."""
        return self._trail_group

    def _trail_option_changed(self, key: str, value):
        """Save a trail option and emit the change signal."""
        self.settings.set("trail", key, value=value)
        self.settings.save_settings()
        self.trailOptionsChanged.emit()

    def _load_trail_options_to_ui(self):
        """Reload trail option widgets from settings (called by load_settings_to_ui)."""
        def _set_btn_color(btn, key, default):
            c = self.settings.get("trail", key, default=default)
            btn.setStyleSheet(f"background-color: {c}; border: 1px solid #666;")

        _set_btn_color(self._drone_color_btn,        "drone_color",        "#cc0000")
        _set_btn_color(self._drone_marker_color_btn, "drone_marker_color", "#cc0000")
        _set_btn_color(self._vessel_color_btn,       "vessel_color",       "#0066cc")
        _set_btn_color(self._vessel_marker_color_btn,"vessel_marker_color","#0066cc")

        def _set_spin(sp, key, default):
            sp.blockSignals(True)
            sp.setValue(self.settings.get("trail", key, default=default))
            sp.blockSignals(False)

        _set_spin(self._drone_line_weight,  "drone_line_weight",  2)
        _set_spin(self._drone_point_radius, "drone_point_radius", 3)
        _set_spin(self._drone_opacity,      "drone_opacity",      0.8)
        _set_spin(self._vessel_line_weight, "vessel_line_weight", 2)
        _set_spin(self._vessel_opacity,     "vessel_opacity",     0.7)

    # =========================================================================
    # LOAD SETTINGS FROM MANAGER TO UI
    # =========================================================================

    def load_settings_to_ui(self):
        """Load settings from SettingsManager into UI widgets"""

        # Database
        db_path = self.settings.get("database", "db_path", default="")
        self.ui.lineEdit_db_path.setText(db_path)

        # Populate recent databases
        recent_dbs = self.settings.get("database", "last_used_dbs", default=[])
        self.ui.comboBox_recent_dbs.clear()
        if recent_dbs:
            self.ui.comboBox_recent_dbs.addItems(recent_dbs)

        # Display
        data_font_size = self.settings.get("display", "data_font_size", default=12)
        self.ui.spinBox_data_font_size.setValue(data_font_size)

        # Drone trail style — block signals to avoid side effects during load
        drone_trail_style = self.settings.get("map_display", "drone_trail_style", default="line")
        style_index = {"points": 0, "line": 1, "both": 2}.get(drone_trail_style, 1)
        self.ui.comboBox_drone_trail_style.blockSignals(True)
        self.ui.comboBox_drone_trail_style.setCurrentIndex(style_index)
        self.ui.comboBox_drone_trail_style.blockSignals(False)

        # MQTT
        mqtt_enabled = self.settings.get("mqtt", "enabled", default=False)
        self.ui.checkBox_mqtt_enabled.setChecked(mqtt_enabled)
        self.ui.lineEdit_mqtt_host.setText(self.settings.get("mqtt", "host", default="192.168.29.111"))
        self.ui.spinBox_mqtt_port.setValue(self.settings.get("mqtt", "port", default=1883))
        use_ins = self.settings.get("mqtt", "use_ins_position", default=False)
        self.ui.checkBox_mqtt_use_ins.setChecked(use_ins)
        self._on_mqtt_enabled_toggled(mqtt_enabled)

        # STDBIN / surveydriver
        self.ui.spinBox_stdbin_ipc_port.setValue(
            self.settings.get("stdbin", "ipc_port", default=9876))
        self.ui.lineEdit_stdbin_phins_ip.setText(
            self.settings.get("stdbin", "phins_ip", default="192.168.36.235"))
        self.ui.spinBox_stdbin_phins_port.setValue(
            self.settings.get("stdbin", "phins_port", default=1886))
        self.ui.checkBox_surveydriver_console.setChecked(
            self.settings.get("stdbin", "show_console", default=True))

        # Trail appearance options
        if hasattr(self, '_trail_group'):
            self._load_trail_options_to_ui()

        print("[SettingsPanel] Settings loaded to UI")

    # =========================================================================
    # SAVE SETTINGS FROM UI TO MANAGER
    # =========================================================================

    def save_settings_from_ui(self):
        """Save settings from UI widgets to SettingsManager"""

        # Database
        db_path = self.ui.lineEdit_db_path.text()
        self.settings.set("database", "db_path", value=db_path)

        # Display
        self.settings.set("display", "data_font_size",
                         value=self.ui.spinBox_data_font_size.value())

        # Drone trail style
        style_map = {0: "points", 1: "line", 2: "both"}
        drone_trail_style = style_map.get(self.ui.comboBox_drone_trail_style.currentIndex(), "line")
        self.settings.set("map_display", "drone_trail_style", value=drone_trail_style)

        # MQTT
        self.settings.set("mqtt", "enabled", value=self.ui.checkBox_mqtt_enabled.isChecked())
        self.settings.set("mqtt", "host", value=self.ui.lineEdit_mqtt_host.text())
        self.settings.set("mqtt", "port", value=self.ui.spinBox_mqtt_port.value())
        self.settings.set("mqtt", "use_ins_position", value=self.ui.checkBox_mqtt_use_ins.isChecked())

        # STDBIN / surveydriver
        self.settings.set("stdbin", "ipc_port", value=self.ui.spinBox_stdbin_ipc_port.value())
        self.settings.set("stdbin", "phins_ip", value=self.ui.lineEdit_stdbin_phins_ip.text())
        self.settings.set("stdbin", "phins_port", value=self.ui.spinBox_stdbin_phins_port.value())
        self.settings.set("stdbin", "show_console", value=self.ui.checkBox_surveydriver_console.isChecked())

        print("[SettingsPanel] Settings saved from UI")

    # =========================================================================
    # SLOT HANDLERS
    # =========================================================================

    def on_browse_database(self):
        """Handle browse database button click"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleziona Database SQLite",
            "",
            "Database Files (*.db);;All Files (*)"
        )

        if file_path:
            # Validate database
            if self.settings.validate_database_path(file_path):
                self.ui.lineEdit_db_path.setText(file_path)
                self.settings.add_recent_database(file_path)

                # Reload recent databases dropdown
                recent_dbs = self.settings.get("database", "last_used_dbs", default=[])
                self.ui.comboBox_recent_dbs.clear()
                self.ui.comboBox_recent_dbs.addItems(recent_dbs)

                print(f"[SettingsPanel] Database selected: {file_path}")

                # Read database configuration to identify targets
                self._read_database_config(file_path)
            else:
                QMessageBox.warning(
                    self,
                    "Database Invalido",
                    f"Il file selezionato non è un database SQLite valido:\n{file_path}"
                )

    def on_recent_db_selected(self, db_path: str):
        """Handle selection from recent databases dropdown"""
        if db_path:
            self.ui.lineEdit_db_path.setText(db_path)
            print(f"[SettingsPanel] Recent DB selected: {db_path}")

    def on_drone_trail_style_changed(self, index: int):
        """Handle drone trail style combobox change - immediate update"""
        style_map = {0: "points", 1: "line", 2: "both"}
        style = style_map.get(index, "points")
        print(f"[SettingsPanel] Drone trail style changed to: {style}")

        # Save to settings
        self.settings.set("map_display", "drone_trail_style", value=style)
        self.settings.save_settings()

        # Emit signal for immediate map update
        self.droneTrailStyleChanged.emit(style)

    def _on_mqtt_enabled_toggled(self, enabled: bool):
        """Enable/disable MQTT connection fields based on checkbox state."""
        self.ui.lineEdit_mqtt_host.setEnabled(enabled)
        self.ui.spinBox_mqtt_port.setEnabled(enabled)
        self.ui.checkBox_mqtt_use_ins.setEnabled(enabled)

    def on_apply_settings(self):
        """Handle apply button click"""
        # Validate database path if set
        db_path = self.ui.lineEdit_db_path.text()
        if db_path and not self.settings.validate_database_path(db_path):
            reply = QMessageBox.question(
                self,
                "Database Non Valido",
                "Il database selezionato non è valido. Vuoi continuare comunque?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if reply == QMessageBox.No:
                return

        # Save settings from UI
        self.save_settings_from_ui()

        # Save to file
        if self.settings.save_settings():
            QMessageBox.information(
                self,
                "Impostazioni Salvate",
                "Le impostazioni sono state salvate con successo!"
            )

            # Emit signals
            self.settingsChanged.emit()
            if db_path:
                self.databaseChanged.emit(db_path)
        else:
            QMessageBox.critical(
                self,
                "Errore",
                "Errore durante il salvataggio delle impostazioni."
            )

    def _read_database_config(self, db_path: str):
        """
        Read database configuration to identify targets (vessels and drones).
        Shows a dialog with detected targets.
        """
        try:
            from src.data.database_config import DatabaseConfig

            config = DatabaseConfig(db_path)
            if config.read_config():
                # Build message with detected targets
                vessels = config.get_vessel_targets()
                drones = config.get_usbl_targets()

                message = "<h3>Database analizzato con successo!</h3>"
                message += f"<p><b>Periodo dati:</b> {config.time_range[0] if config.time_range else 'N/A'} - {config.time_range[1] if config.time_range else 'N/A'}</p>"

                if vessels:
                    message += "<h4>Vessels rilevati:</h4>"
                    for v in vessels:
                        message += f"<p><b>{v['name']}</b> (ID: {v['id']})</p>"

                        # Show sensors for this vessel
                        sensors = config.get_target_sensors(v['id'])
                        if sensors:
                            message += "<ul style='margin-left: 20px; font-size: 0.9em;'>"
                            # Group sensors by device
                            devices_map = {}
                            for sensor in sensors:
                                dev_name = sensor['device_name']
                                if dev_name not in devices_map:
                                    devices_map[dev_name] = []
                                devices_map[dev_name].append(sensor)

                            for dev_name, dev_sensors in devices_map.items():
                                data_types = [f"{s['data_type_name']}" for s in dev_sensors]
                                message += f"<li>{dev_name}: {', '.join(set(data_types))}</li>"
                            message += "</ul>"
                        else:
                            message += "<p style='margin-left: 20px; font-size: 0.9em; color: orange;'><i>Nessun sensore con dati</i></p>"
                else:
                    message += "<p><i>Nessun vessel trovato</i></p>"

                if drones:
                    message += "<h4>USBL/Droni rilevati:</h4>"
                    for d in drones:
                        message += f"<p><b>{d['name']}</b> (ID: {d['id']})</p>"

                        # Show sensors for this USBL target
                        sensors = config.get_target_sensors(d['id'])
                        if sensors:
                            message += "<ul style='margin-left: 20px; font-size: 0.9em;'>"
                            devices_map = {}
                            for sensor in sensors:
                                dev_name = sensor['device_name']
                                if dev_name not in devices_map:
                                    devices_map[dev_name] = []
                                devices_map[dev_name].append(sensor)

                            for dev_name, dev_sensors in devices_map.items():
                                data_types = [f"{s['data_type_name']}" for s in dev_sensors]
                                message += f"<li>{dev_name}: {', '.join(set(data_types))}</li>"
                            message += "</ul>"
                        else:
                            message += "<p style='margin-left: 20px; font-size: 0.9em; color: orange;'><i>Nessun sensore con dati (normale se non connesso)</i></p>"
                else:
                    message += "<p><i>Nessun USBL/drone trovato</i></p>"

                message += "<p><i>Premi Start nella finestra principale per iniziare il monitoraggio.</i></p>"

                QMessageBox.information(
                    self,
                    "Configurazione Database",
                    message
                )

                # Store config in settings for later use
                target_info = {
                    'vessels': [{'id': v['id'], 'name': v['name']} for v in vessels],
                    'drones': [{'id': d['id'], 'name': d['name']} for d in drones],
                    'time_range': config.time_range
                }
                self.settings.set("database", "target_info", value=target_info)

            else:
                QMessageBox.warning(
                    self,
                    "Errore Configurazione",
                    "Impossibile leggere la configurazione del database."
                )

        except Exception as e:
            print(f"[SettingsPanel] Error reading database config: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(
                self,
                "Errore",
                f"Errore durante la lettura del database:\n{str(e)}"
            )

    def on_save_config(self):
        """Handle export config button click"""
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Esporta Configurazione",
            "config_export.json",
            "JSON Files (*.json);;All Files (*)"
        )

        if file_path:
            # Save current UI state first
            self.save_settings_from_ui()

            if self.settings.export_settings(file_path):
                QMessageBox.information(
                    self,
                    "Configurazione Esportata",
                    f"Configurazione esportata con successo in:\n{file_path}"
                )
            else:
                QMessageBox.critical(
                    self,
                    "Errore",
                    "Errore durante l'esportazione della configurazione."
                )

    def on_load_config(self):
        """Handle import config button click"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Importa Configurazione",
            "",
            "JSON Files (*.json);;All Files (*)"
        )

        if file_path:
            if self.settings.import_settings(file_path):
                # Reload UI with new settings
                self.load_settings_to_ui()

                QMessageBox.information(
                    self,
                    "Configurazione Importata",
                    f"Configurazione importata con successo da:\n{file_path}"
                )

                # Emit signal
                self.settingsChanged.emit()
            else:
                QMessageBox.critical(
                    self,
                    "Errore",
                    "Errore durante l'importazione della configurazione."
                )

    def on_reset_defaults(self):
        """Handle reset defaults button click"""
        reply = QMessageBox.question(
            self,
            "Reset Impostazioni",
            "Sei sicuro di voler ripristinare le impostazioni di default?\n"
            "Tutte le modifiche correnti andranno perse.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            self.settings.reset_to_defaults()
            self.settings.save_settings()
            self.load_settings_to_ui()

            QMessageBox.information(
                self,
                "Reset Completato",
                "Impostazioni ripristinate ai valori di default."
            )

            # Emit signal
            self.settingsChanged.emit()

    # =========================================================================
    # PUBLIC METHODS
    # =========================================================================

    def get_database_path(self) -> str:
        """Get current database path from UI"""
        return self.ui.lineEdit_db_path.text()

    def set_database_path(self, path: str):
        """Set database path in UI"""
        self.ui.lineEdit_db_path.setText(path)

    def get_export_directory(self) -> str:
        """Get export directory from UI"""
        return self.ui.lineEdit_export_dir.text()

    def is_auto_refresh_enabled(self) -> bool:
        """Check if auto refresh is enabled"""
        return self.ui.checkBox_auto_refresh.isChecked()

    def get_refresh_interval(self) -> int:
        """Get refresh interval in seconds"""
        return self.ui.spinBox_refresh_interval.value()


# =============================================================================
# STANDALONE TEST
# =============================================================================

if __name__ == "__main__":
    import sys
    from PySide6.QtWidgets import QApplication
    from src.core.settings_manager import SettingsManager

    app = QApplication(sys.argv)

    # Create settings manager
    settings = SettingsManager("config/config.json")

    # Create and show settings panel
    panel = SettingsPanel(settings)
    panel.setWindowTitle("SINAPS Map Viewer - Settings")
    panel.resize(400, 850)
    panel.show()

    sys.exit(app.exec())
