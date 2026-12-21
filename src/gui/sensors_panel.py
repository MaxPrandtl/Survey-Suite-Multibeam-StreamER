"""
Sensors Panel - Dynamic sensor indicators
Populates the sensors section based on DatabaseConfig
"""

from PySide6.QtWidgets import QWidget, QLabel, QHBoxLayout, QVBoxLayout
from PySide6.QtCore import Qt
from typing import Dict, List


class SensorLED(QWidget):
    """
    A single sensor indicator with LED and label
    """

    # LED StyleSheets
    LED_OFF = """
        QLabel {
            background-color: #555555;
            border-radius: 6px;
            border: 1px solid #333;
        }
    """

    LED_GREEN = """
        QLabel {
            background-color: #4CAF50;
            border-radius: 6px;
            border: 1px solid #2E7D32;
        }
    """

    LED_RED = """
        QLabel {
            background-color: #F44336;
            border-radius: 6px;
            border: 1px solid #C62828;
        }
    """

    LED_YELLOW = """
        QLabel {
            background-color: #FFC107;
            border-radius: 6px;
            border: 1px solid #F57C00;
        }
    """

    def __init__(self, device_id: int, device_name: str, device_type: str, parent=None):
        """
        Initialize sensor LED widget

        Args:
            device_id: Device ID from database
            device_name: Device name (e.g., "Trimble GNSS")
            device_type: Device type (e.g., "nmea", "s2c")
            parent: Parent widget
        """
        super().__init__(parent)

        self.device_id = device_id
        self.device_name = device_name
        self.device_type = device_type

        # Create main vertical layout
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(2)

        # Create horizontal layout for LED + name
        h_layout = QHBoxLayout()
        h_layout.setContentsMargins(0, 0, 0, 0)
        h_layout.setSpacing(5)

        # Create LED indicator (circle)
        self.led = QLabel()
        self.led.setFixedSize(12, 12)
        self.led.setStyleSheet(self.LED_OFF)
        h_layout.addWidget(self.led)

        # Create sensor name label
        self.label = QLabel(device_name)
        self.label.setStyleSheet("""
            QLabel {
                font-size: 11px;
                color: #dddddd;
            }
        """)
        h_layout.addWidget(self.label)

        # Add spacer
        h_layout.addStretch()

        main_layout.addLayout(h_layout)

        # Status text (for GNSS fix type) - initially hidden
        self.status_label = QLabel()
        self.status_label.setStyleSheet("""
            QLabel {
                font-size: 10px;
                color: #aaaaaa;
                margin-left: 17px;
            }
        """)
        self.status_label.setVisible(False)
        main_layout.addWidget(self.status_label)

    def set_state(self, state: str):
        """
        Set LED state

        Args:
            state: "off", "green", "red", "yellow"
        """
        if state == "green":
            self.led.setStyleSheet(self.LED_GREEN)
        elif state == "red":
            self.led.setStyleSheet(self.LED_RED)
        elif state == "yellow":
            self.led.setStyleSheet(self.LED_YELLOW)
        else:
            self.led.setStyleSheet(self.LED_OFF)

    def set_status_text(self, text: str):
        """
        Set additional status text (shown below sensor name)

        Args:
            text: Status text (e.g., "Fix Type: 4 (RTK)")
        """
        self.status_label.setText(text)
        self.status_label.setVisible(bool(text))


class SensorsPanel:
    """
    Manages the sensors panel dynamically based on database configuration
    """

    def __init__(self, container_layout: QVBoxLayout, db_config):
        """
        Initialize sensors panel

        Args:
            container_layout: QVBoxLayout from main_window.ui (sensorsContainerLayout)
            db_config: DatabaseConfig instance with device information
        """
        self.container_layout = container_layout
        self.db_config = db_config
        self.sensor_widgets = {}  # {device_id: SensorLED}

        self._populate_sensors()

    def _populate_sensors(self):
        """
        Populate sensors panel with devices from database config
        """
        if not self.db_config:
            print("[SensorsPanel] No database config available")
            return

        # Get vessel target (should be only one)
        vessels = self.db_config.get_vessel_targets()
        if not vessels:
            print("[SensorsPanel] No vessel found in database")
            return

        vessel = vessels[0]  # Get first vessel
        vessel_id = vessel['id']

        # Get devices for vessel
        devices = self.db_config.get_devices_for_target(vessel_id)

        if not devices:
            print(f"[SensorsPanel] No devices found for vessel {vessel_id}")
            return

        print(f"[SensorsPanel] Creating indicators for {len(devices)} devices")

        # Create sensor widget for each device
        for device in devices:
            device_id = device['id']
            device_name = device['name']
            device_type = device['type_name']

            # Create sensor LED widget
            sensor_widget = SensorLED(device_id, device_name, device_type)

            # Add to layout
            self.container_layout.addWidget(sensor_widget)

            # Store reference
            self.sensor_widgets[device_id] = sensor_widget

            print(f"[SensorsPanel] Added sensor: ID {device_id} - {device_name} ({device_type})")

    def get_sensor_widget(self, device_id: int) -> SensorLED:
        """
        Get sensor widget by device ID

        Args:
            device_id: Device ID

        Returns:
            SensorLED widget or None
        """
        return self.sensor_widgets.get(device_id)

    def update_sensor_state(self, device_id: int, state: str):
        """
        Update sensor LED state

        Args:
            device_id: Device ID
            state: "off", "green", "red", "yellow"
        """
        widget = self.get_sensor_widget(device_id)
        if widget:
            widget.set_state(state)

    def update_sensor_status(self, device_id: int, status_text: str):
        """
        Update sensor status text

        Args:
            device_id: Device ID
            status_text: Status text to display
        """
        widget = self.get_sensor_widget(device_id)
        if widget:
            widget.set_status_text(status_text)

    def get_device_by_name_pattern(self, pattern: str) -> int:
        """
        Get device ID by name pattern (case insensitive)

        Args:
            pattern: Pattern to match (e.g., "gnss", "ahrs", "usbl")

        Returns:
            Device ID or None
        """
        pattern_lower = pattern.lower()
        for device_id, widget in self.sensor_widgets.items():
            if pattern_lower in widget.device_name.lower():
                return device_id
        return None

    def get_device_by_type(self, device_type: str) -> int:
        """
        Get device ID by type name

        Args:
            device_type: Type name (e.g., "nmea", "s2c")

        Returns:
            Device ID or None
        """
        for device_id, widget in self.sensor_widgets.items():
            if widget.device_type == device_type:
                return device_id
        return None
