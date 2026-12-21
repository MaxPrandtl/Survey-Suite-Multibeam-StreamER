"""
MQTT Worker — auxiliary sensor data (pa200, miniSVS, miniCT).

Heading, roll, pitch, lat, lon, depth and DVL altitude all come from
surveydriver via StdbinIPCWorker.  This worker handles the remaining
sensors that are MQTT-only:

  pa200/range          → altimeter range (m)
  miniSVS/soundSpeed   → sound velocity (m/s)
  miniSVS/pressure     → pressure (dbar)
  miniCT/temperature   → temperature (°C)
  miniCT/conductivity  → conductivity (mS/cm)

Sample-and-hold pattern:
  - On each message the value is stored in a threading.Lock-protected dict.
  - The main thread reads the dict via latest() at 5 Hz (QTimer) — no
    per-packet Qt signals, so the UI is never flooded.

Payload format: "value timestamp qos" (space-separated).
"""

import threading

import paho.mqtt.client as mqtt_client
from paho.mqtt.enums import CallbackAPIVersion
from PySide6.QtCore import QThread, Signal


_TOPICS = [
    "pa200/range",
    "miniSVS/soundSpeed",
    "miniSVS/pressure",
    "miniCT/temperature",
    "miniCT/conductivity",
]


class MQTTWorker(QThread):
    """
    Worker thread for auxiliary MQTT sensor data.

    Signals:
        connection_status  "connected" | "disconnected" | "error"
        error_occurred     human-readable error string
    """

    connection_status = Signal(str)
    error_occurred    = Signal(str)

    def __init__(self, host: str, port: int, parent=None):
        super().__init__(parent)
        self.host     = host
        self.port     = port
        self.running  = False
        self._client  = None
        self._lock    = threading.Lock()
        self._data: dict = {}
        print(f"[MQTTWorker] Initialized: {host}:{port}")

    # ── Public API ─────────────────────────────────────────────────────────────

    def stop(self):
        self.running = False
        if self._client:
            try:
                self._client.loop_stop()
                self._client.disconnect()
            except Exception:
                pass

    def latest(self) -> dict:
        """Thread-safe snapshot of the most recent sensor values."""
        with self._lock:
            return dict(self._data)

    # ── QThread.run ────────────────────────────────────────────────────────────

    def run(self):
        self.running = True
        print("[MQTTWorker] Thread started")
        try:
            self._client = mqtt_client.Client(
                callback_api_version=CallbackAPIVersion.VERSION2
            )
            self._client.on_connect    = self._on_connect
            self._client.on_disconnect = self._on_disconnect
            self._client.on_message    = self._on_message

            print(f"[MQTTWorker] Connecting to {self.host}:{self.port}...")
            self._client.connect(self.host, self.port, keepalive=60)
            self._client.loop_start()

            while self.running:
                self.msleep(100)

        except Exception as e:
            print(f"[MQTTWorker] Error: {e}")
            self.error_occurred.emit(str(e))
            self.connection_status.emit("error")
        finally:
            if self._client:
                try:
                    self._client.loop_stop()
                    self._client.disconnect()
                except Exception:
                    pass
            print("[MQTTWorker] Thread stopped")

    # ── Callbacks ──────────────────────────────────────────────────────────────

    def _on_connect(self, client, userdata, connect_flags, reason_code, properties):
        if reason_code.is_failure:
            print(f"[MQTTWorker] Connection failed: {reason_code}")
            self.connection_status.emit("error")
            self.error_occurred.emit(f"Connection failed: {reason_code}")
        else:
            print(f"[MQTTWorker] Connected to {self.host}:{self.port}")
            self.connection_status.emit("connected")
            for topic in _TOPICS:
                client.subscribe(topic)
                print(f"[MQTTWorker] Subscribed to: {topic}")

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties):
        print(f"[MQTTWorker] Disconnected: {reason_code}")
        self.connection_status.emit("disconnected")

    def _on_message(self, client, userdata, message):
        try:
            payload = message.payload.decode("utf-8").strip()
            parts   = payload.split() if " " in payload else payload.split(";")
            if not parts:
                return
            value = float(parts[0])
            key   = message.topic   # e.g. "pa200/range"
            with self._lock:
                self._data[key] = value
        except Exception as e:
            print(f"[MQTTWorker] Parse error on '{message.topic}': {e}")
