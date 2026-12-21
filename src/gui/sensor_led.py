"""
Sensor LED - Simple LED indicator widget with blink support
"""

from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtGui import QPainter, QColor, QPen


class SensorLED(QWidget):
    """
    LED indicator widget with support for blink animations
    """

    # LED Colors
    COLOR_OFF = QColor("#555555")
    COLOR_GREEN = QColor("#4CAF50")
    COLOR_RED = QColor("#F44336")
    COLOR_YELLOW = QColor("#FFC107")

    def __init__(self, device_id: int, parent=None):
        """
        Initialize LED widget

        Args:
            device_id: Device ID from database
            parent: Parent widget
        """
        super().__init__(parent)

        self.device_id = device_id
        self.current_color = self.COLOR_OFF
        self.target_color = self.COLOR_OFF
        self.is_blinking = False
        self.blink_visible = True

        # Blink timer
        self.blink_timer = QTimer(self)
        self.blink_timer.timeout.connect(self._toggle_blink)
        self.blink_timer.setInterval(500)  # 500ms blink interval

        # Set fixed size for LED circle
        self.setFixedSize(14, 14)

        # Tooltip showing device ID
        self.setToolTip(f"Device {device_id}")

    def set_state(self, state: str):
        """
        Set LED state from WebSocket STATE message

        Args:
            state: e.g. "blink-green", "blink-red", "offline", "online"
        """
        state_lower = state.lower()

        # Parse color from state
        if "green" in state_lower:
            self.target_color = self.COLOR_GREEN
        elif "red" in state_lower:
            self.target_color = self.COLOR_RED
        elif "yellow" in state_lower:
            self.target_color = self.COLOR_YELLOW
        elif "offline" in state_lower:
            self.target_color = self.COLOR_OFF
        else:
            self.target_color = self.COLOR_OFF

        # Parse animation from state
        if "blink" in state_lower:
            # Only start timer if not already blinking
            if not self.is_blinking:
                self.is_blinking = True
                self.blink_visible = True
                self.blink_timer.start()
            # If already blinking, just update the color without restarting timer
        else:
            self.is_blinking = False
            self.blink_timer.stop()
            self.blink_visible = True

        self._update_color()

    def _toggle_blink(self):
        """Toggle blink visibility"""
        self.blink_visible = not self.blink_visible
        self._update_color()

    def _update_color(self):
        """Update current color based on blink state"""
        if self.is_blinking and not self.blink_visible:
            self.current_color = self.COLOR_OFF
        else:
            self.current_color = self.target_color

        self.update()  # Trigger repaint

    def sizeHint(self):
        """Return preferred size"""
        return QSize(14, 14)

    def paintEvent(self, event):
        """Custom paint to draw perfect circle"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Draw filled circle that fits widget size
        size = min(self.width(), self.height())
        painter.setBrush(self.current_color)
        painter.setPen(QPen(self.current_color.darker(120), 1))
        painter.drawEllipse(1, 1, size - 2, size - 2)  # Leave 1px margin for border
