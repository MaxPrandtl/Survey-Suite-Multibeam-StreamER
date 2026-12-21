"""
Pin Dialog for creating and editing manual georeferenced pins
"""

from datetime import datetime
from typing import Dict, Optional

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLineEdit, QTextEdit, QDoubleSpinBox, QComboBox,
    QCheckBox, QDialogButtonBox, QGroupBox,
    QFrame
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette


# Pin colors with display names and AwesomeMarkers color names
PIN_COLORS = {
    "Rosso": "red",
    "Rosso scuro": "darkred",
    "Salmone": "lightred",
    "Arancione": "orange",
    "Beige": "beige",
    "Verde": "green",
    "Verde scuro": "darkgreen",
    "Verde chiaro": "lightgreen",
    "Blu": "blue",
    "Azzurro chiaro": "lightblue",
    "Azzurro": "cadetblue",
    "Viola": "purple",
    "Viola scuro": "darkpurple",
    "Bianco": "white",
    "Grigio": "gray",
    "Grigio chiaro": "lightgray",
    "Nero": "black",
}

# Pin icons with display names and FontAwesome icon names
PIN_ICONS = {
    "Marker": "map-marker",
    "Ancora": "anchor",
    "Bandiera": "flag",
    "Nave": "ship",
    "Boa": "life-ring",
    "Attenzione": "exclamation-triangle",
    "Stella": "star"
}


class PinDialog(QDialog):
    """
    Dialog for creating or editing a manual pin.

    Allows the user to set:
    - Title (required)
    - Notes (optional, multiline)
    - Depth (optional)
    - Style: color, icon, label visibility
    """

    def __init__(
        self,
        lat: float,
        lon: float,
        parent=None,
        existing_pin: Optional[Dict] = None
    ):
        """
        Initialize the pin dialog.

        Args:
            lat: Latitude of the pin location
            lon: Longitude of the pin location
            parent: Parent widget
            existing_pin: Existing pin data for editing (None for new pin)
        """
        super().__init__(parent)

        self.lat = lat
        self.lon = lon
        self.existing_pin = existing_pin
        self.is_editing = existing_pin is not None

        self._setup_ui()
        self._load_data()

    def _setup_ui(self):
        """Setup the dialog UI."""
        self.setWindowTitle("Modifica Pin" if self.is_editing else "Nuovo Pin")
        self.setMinimumWidth(400)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # === Location Group (editable) ===
        location_group = QGroupBox("Posizione")
        location_layout = QFormLayout(location_group)

        self.lat_edit = QLineEdit(f"{self.lat:.6f}")
        self.lat_edit.setPlaceholderText("es. 41.012838")
        self.lon_edit = QLineEdit(f"{self.lon:.6f}")
        self.lon_edit.setPlaceholderText("es. 8.873168")

        location_layout.addRow("Latitudine:", self.lat_edit)
        location_layout.addRow("Longitudine:", self.lon_edit)

        layout.addWidget(location_group)

        # === Details Group ===
        details_group = QGroupBox("Dettagli")
        details_layout = QFormLayout(details_group)

        # Title (required)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Inserisci il titolo del pin...")
        self.title_edit.setMaxLength(100)
        details_layout.addRow("Titolo *:", self.title_edit)

        # Notes (optional)
        self.notes_edit = QTextEdit()
        self.notes_edit.setPlaceholderText("Note opzionali...")
        self.notes_edit.setMaximumHeight(100)
        details_layout.addRow("Note:", self.notes_edit)

        # Depth (optional)
        depth_layout = QHBoxLayout()
        self.depth_spin = QDoubleSpinBox()
        self.depth_spin.setRange(0, 10000)
        self.depth_spin.setDecimals(1)
        self.depth_spin.setSuffix(" m")
        self.depth_spin.setSpecialValueText("Non specificata")
        self.depth_spin.setValue(0)
        depth_layout.addWidget(self.depth_spin)
        depth_layout.addStretch()
        details_layout.addRow("Profondità:", depth_layout)

        layout.addWidget(details_group)

        # === Style Group ===
        style_group = QGroupBox("Stile")
        style_layout = QFormLayout(style_group)

        # Color
        color_layout = QHBoxLayout()
        self.color_combo = QComboBox()
        for display_name, color_value in PIN_COLORS.items():
            self.color_combo.addItem(display_name, color_value)
        self.color_combo.currentIndexChanged.connect(self._update_color_preview)
        color_layout.addWidget(self.color_combo)

        self.color_preview = QFrame()
        self.color_preview.setFixedSize(24, 24)
        self.color_preview.setFrameStyle(QFrame.Box | QFrame.Plain)
        color_layout.addWidget(self.color_preview)
        color_layout.addStretch()

        style_layout.addRow("Colore:", color_layout)

        # Icon
        self.icon_combo = QComboBox()
        for display_name, icon_value in PIN_ICONS.items():
            self.icon_combo.addItem(display_name, icon_value)
        style_layout.addRow("Icona:", self.icon_combo)

        # Label visibility
        self.label_visible_check = QCheckBox("Mostra sempre il titolo sulla mappa")
        style_layout.addRow("Etichetta:", self.label_visible_check)

        layout.addWidget(style_group)

        # === Buttons ===
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        self.button_box.accepted.connect(self._on_accept)
        self.button_box.rejected.connect(self.reject)

        layout.addWidget(self.button_box)

        # Initial color preview
        self._update_color_preview()

    def _update_color_preview(self):
        """Update the color preview frame using actual AwesomeMarkers hex values."""
        color_map = {
            "red": "#D63E2A",
            "darkred": "#A23336",
            "lightred": "#FF8E7F",
            "orange": "#F69730",
            "beige": "#FFCB92",
            "green": "#72B026",
            "darkgreen": "#728224",
            "lightgreen": "#BBF970",
            "blue": "#38AADD",
            "lightblue": "#8ADAFF",
            "cadetblue": "#436978",
            "purple": "#D252B9",
            "darkpurple": "#5B396B",
            "white": "#FBFBFB",
            "gray": "#575757",
            "lightgray": "#A3A3A3",
            "black": "#303030",
        }
        color_value = self.color_combo.currentData()
        hex_color = color_map.get(color_value, "#D63E2A")
        self.color_preview.setStyleSheet(
            f"background-color: {hex_color}; border: 1px solid #333;"
        )

    def _load_data(self):
        """Load existing pin data into the form."""
        if not self.existing_pin:
            return

        pin = self.existing_pin

        # Coordinates (override pre-filled values with saved pin values)
        self.lat_edit.setText(f"{pin.get('lat', self.lat):.6f}")
        self.lon_edit.setText(f"{pin.get('lon', self.lon):.6f}")

        # Title
        self.title_edit.setText(pin.get("title", ""))

        # Notes
        self.notes_edit.setPlainText(pin.get("notes", ""))

        # Depth
        depth = pin.get("depth")
        if depth is not None and depth != "":
            self.depth_spin.setValue(float(depth))
        else:
            self.depth_spin.setValue(0)

        # Style
        style = pin.get("style", {})

        # Color
        color = style.get("color", "red")
        for i in range(self.color_combo.count()):
            if self.color_combo.itemData(i) == color:
                self.color_combo.setCurrentIndex(i)
                break

        # Icon
        icon = style.get("icon", "map-marker")
        for i in range(self.icon_combo.count()):
            if self.icon_combo.itemData(i) == icon:
                self.icon_combo.setCurrentIndex(i)
                break

        # Label visibility
        self.label_visible_check.setChecked(style.get("labelVisible", False))

    def _on_accept(self):
        """Handle OK button click."""
        # Validate title
        title = self.title_edit.text().strip()
        if not title:
            self.title_edit.setFocus()
            self.title_edit.setStyleSheet("border: 1px solid red;")
            return

        # Validate coordinates
        try:
            lat = float(self.lat_edit.text().strip().replace(",", "."))
            if not (-90.0 <= lat <= 90.0):
                raise ValueError
        except ValueError:
            self.lat_edit.setFocus()
            self.lat_edit.setStyleSheet("border: 1px solid red;")
            return

        try:
            lon = float(self.lon_edit.text().strip().replace(",", "."))
            if not (-180.0 <= lon <= 180.0):
                raise ValueError
        except ValueError:
            self.lon_edit.setFocus()
            self.lon_edit.setStyleSheet("border: 1px solid red;")
            return

        self.accept()

    def get_pin_data(self) -> Dict:
        """
        Get the pin data from the form.

        Returns:
            Dict with pin data including title, notes, depth, style, etc.
        """
        # Get depth (0 means not specified)
        depth_value = self.depth_spin.value()
        depth = depth_value if depth_value > 0 else None

        lat = float(self.lat_edit.text().strip().replace(",", "."))
        lon = float(self.lon_edit.text().strip().replace(",", "."))

        pin_data = {
            "title": self.title_edit.text().strip(),
            "lat": lat,
            "lon": lon,
            "notes": self.notes_edit.toPlainText().strip(),
            "depth": depth,
            "style": {
                "color": self.color_combo.currentData(),
                "icon": self.icon_combo.currentData(),
                "labelVisible": self.label_visible_check.isChecked()
            }
        }

        # Preserve ID and timestamp if editing
        if self.existing_pin:
            if "id" in self.existing_pin:
                pin_data["id"] = self.existing_pin["id"]
            if "timestamp" in self.existing_pin:
                pin_data["timestamp"] = self.existing_pin["timestamp"]

        return pin_data
