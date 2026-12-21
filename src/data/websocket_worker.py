"""
WebSocket Worker for real-time vessel data streaming from SINAPS

This worker connects to the SINAPS WebSocket server and streams
vessel position and attitude data in real-time, eliminating the need
for continuous database polling in live mode.
"""

import asyncio
import json
import websockets
from PySide6.QtCore import QThread, Signal
from datetime import datetime


class WebSocketWorker(QThread):
    """
    Worker thread for WebSocket connection to SINAPS server

    Connects to ws://localhost:10005/ and streams real-time data for vessel.
    Emits signals when new position/attitude data is received.
    """

    # Signals
    vessel_data_ready = Signal(dict)  # Emitted when vessel position/attitude received (some fields may be None)
    drone_data_ready = Signal(dict)   # Emitted when drone USBL data received (x, y, z relative coords)
    state_received = Signal(int, str)  # Emitted when state message received (device_id, state)
    einfo_received = Signal(int, dict)  # Emitted when einfo message received (device_id, data)
    connection_status = Signal(str)   # Connection status: "connected", "disconnected", "error"
    error_occurred = Signal(str)      # Error messages
    message_received = Signal(dict)   # Raw message (for debugging)

    # Default target IDs (fallback if not provided)
    DEFAULT_VESSEL_IDS = [3]
    DEFAULT_DRONE_IDS = [2, 4]

    def __init__(self, uri="ws://localhost:10005/", vessel_ids=None, drone_ids=None, parent=None):
        """
        Initialize WebSocket worker

        Args:
            uri: WebSocket URI (default: ws://localhost:10005/)
            vessel_ids: List of vessel target IDs (from DatabaseConfig)
            drone_ids: List of drone/USBL target IDs (from DatabaseConfig)
            parent: Parent QObject
        """
        super().__init__(parent)
        self.uri = uri
        self.running = False
        self.reconnect_delay = 1.0  # seconds
        self.max_reconnect_delay = 30.0  # max delay between reconnects

        # Use provided IDs or fallback to defaults
        self.vessel_ids = vessel_ids if vessel_ids is not None else self.DEFAULT_VESSEL_IDS
        self.drone_ids = drone_ids if drone_ids is not None else self.DEFAULT_DRONE_IDS

        print(f"[WebSocketWorker] Initialized with URI: {uri}")
        print(f"[WebSocketWorker] Vessel IDs: {self.vessel_ids}, Drone IDs: {self.drone_ids}")

    def run(self):
        """
        Main thread entry point
        Starts the asyncio event loop for WebSocket connection
        """
        self.running = True
        print("[WebSocketWorker] Thread started")

        try:
            # Create new event loop for this thread
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            # Run the WebSocket loop
            loop.run_until_complete(self._websocket_loop())

        except Exception as e:
            print(f"[WebSocketWorker] Thread error: {e}")
            self.error_occurred.emit(f"Thread error: {e}")
        finally:
            print("[WebSocketWorker] Thread stopped")

    async def _websocket_loop(self):
        """
        Main WebSocket connection loop with auto-reconnect
        """
        current_delay = self.reconnect_delay

        while self.running:
            try:
                print(f"[WebSocketWorker] Connecting to {self.uri}...")
                self.connection_status.emit("connecting")

                async with websockets.connect(self.uri) as websocket:
                    print("[WebSocketWorker] Connected successfully")
                    self.connection_status.emit("connected")

                    # Reset reconnect delay on successful connection
                    current_delay = self.reconnect_delay

                    # Message receiving loop
                    while self.running:
                        try:
                            # Receive message with timeout
                            message = await asyncio.wait_for(
                                websocket.recv(),
                                timeout=5.0
                            )

                            # Parse and process message
                            self._process_message(message)

                        except asyncio.TimeoutError:
                            # Timeout is normal, just continue
                            continue

                        except websockets.exceptions.ConnectionClosed:
                            print("[WebSocketWorker] Connection closed by server")
                            self.connection_status.emit("disconnected")
                            break

            except ConnectionRefusedError:
                error_msg = f"Connection refused - is SINAPS running?"
                print(f"[WebSocketWorker] {error_msg}")
                self.error_occurred.emit(error_msg)
                self.connection_status.emit("error")

            except Exception as e:
                error_msg = f"Connection error: {e}"
                print(f"[WebSocketWorker] {error_msg}")
                self.error_occurred.emit(error_msg)
                self.connection_status.emit("error")

            # Wait before reconnecting (exponential backoff)
            if self.running:
                print(f"[WebSocketWorker] Reconnecting in {current_delay:.1f}s...")
                await asyncio.sleep(current_delay)
                current_delay = min(current_delay * 2, self.max_reconnect_delay)

    def _process_message(self, message: str):
        """
        Process received WebSocket message

        Args:
            message: Raw message string (JSON)
        """
        try:
            data = json.loads(message)
            msg_type = data.get("name", "unknown")

            # Emit raw message for debugging
            self.message_received.emit(data)

            # Process FIX messages (position + attitude)
            if msg_type == "fix":
                self._process_fix_message(data)

            # Process EINFO messages (fix quality)
            elif msg_type == "einfo":
                self._process_einfo_message(data)

            # Process STATE messages
            elif msg_type == "state":
                self._process_state_message(data)

        except json.JSONDecodeError as e:
            print(f"[WebSocketWorker] JSON decode error: {e}")
            self.error_occurred.emit(f"Invalid JSON: {e}")

        except Exception as e:
            print(f"[WebSocketWorker] Message processing error: {e}")
            self.error_occurred.emit(f"Processing error: {e}")

    def _process_fix_message(self, data: dict):
        """
        Process FIX message (position + attitude)

        Message structure:
        {
          "name": "fix",
          "data": {
            "id": 3,  // Target ID (3=vessel, 2/4=drone)
            "data": {
              "id": 1184939,  // Fix ID
              "crp": [x, y, z],  // For vessel: [lat, lon, alt], for drone: [x_m, y_m, depth_m] relative
              "einfo": {
                "ftime": timestamp_ms,
                "rpy": [roll, pitch, yaw]
              }
            }
          }
        }

        Args:
            data: Parsed message dict
        """
        try:
            target_id = data.get("data", {}).get("id")
            fix_data = data.get("data", {}).get("data", {})

            # Extract common data
            crp = fix_data.get("crp", [])
            has_position = len(crp) >= 3
            einfo = fix_data.get("einfo", {})
            rpy = einfo.get("rpy", [])
            ftime = einfo.get("ftime", 0)
            fix_id = fix_data.get("id", 0)

            # Process VESSEL data - CRP contains absolute lat/lon/alt
            if target_id in self.vessel_ids:
                if has_position:
                    latitude = crp[0]
                    longitude = crp[1]
                    altitude = crp[2]
                else:
                    latitude = longitude = altitude = None

                if len(rpy) >= 3:
                    roll, pitch, yaw = rpy[0], rpy[1], rpy[2]
                else:
                    roll = pitch = yaw = None

                vessel_data = {
                    "target_id": target_id,
                    "fix_id": fix_id,
                    "latitude": latitude,
                    "longitude": longitude,
                    "altitude": altitude,
                    "roll": roll,
                    "pitch": pitch,
                    "yaw": yaw,
                    "heading": yaw,  # Alias for compatibility
                    "timestamp_ms": ftime,
                    "timestamp": datetime.fromtimestamp(ftime / 1000.0) if ftime > 0 else datetime.now()
                }
                self.vessel_data_ready.emit(vessel_data)

            # Process DRONE data - USBL fix with absolute coordinates
            elif target_id in self.drone_ids:
                # Drone fix has a different structure:
                # - geod: [lat, lon, alt] absolute geodetic coordinates
                # - ned: [north, east, down] offset in meters
                # - xyd: [x, y, depth] offset in meters
                # - xyz: [x, y, z] raw coordinates in meters
                # - einfo: extended info (rssi, integrity, accuracy, etc.)

                geod = fix_data.get("geod", [])
                ned = fix_data.get("ned", [])
                xyd = fix_data.get("xyd", [])
                xyz = fix_data.get("xyz", [])

                # Use geod for absolute position (already converted by USBL system)
                if len(geod) >= 3:
                    latitude = geod[0]
                    longitude = geod[1]
                    altitude = geod[2]
                else:
                    latitude = longitude = altitude = None

                # Extract XYZ raw coordinates
                xyz_x = xyz[0] if len(xyz) >= 1 else None
                xyz_y = xyz[1] if len(xyz) >= 2 else None
                xyz_z = xyz[2] if len(xyz) >= 3 else None

                # Extract NED offsets
                ned_n = ned[0] if len(ned) >= 1 else None
                ned_e = ned[1] if len(ned) >= 2 else None
                ned_d = ned[2] if len(ned) >= 3 else None

                # Extract XYD offsets (for depth display)
                xyd_x = xyd[0] if len(xyd) >= 1 else None
                xyd_y = xyd[1] if len(xyd) >= 2 else None
                xyd_d = xyd[2] if len(xyd) >= 3 else None

                # Get extended info from einfo
                drone_einfo = fix_data.get("einfo", {})
                ftime = drone_einfo.get("ftime", 0)
                rssi = drone_einfo.get("rssi")           # Signal strength (dB)
                integrity = drone_einfo.get("integrity") # Fix integrity
                accuracy = drone_einfo.get("accuracy")   # Position accuracy (m)

                drone_data = {
                    "target_id": target_id,
                    "fix_id": fix_id,
                    # Absolute geodetic position
                    "latitude": latitude,
                    "longitude": longitude,
                    "altitude": altitude,
                    # XYZ raw coordinates (meters)
                    "xyz_x": xyz_x,
                    "xyz_y": xyz_y,
                    "xyz_z": xyz_z,
                    # NED offsets (meters)
                    "ned_n": ned_n,
                    "ned_e": ned_e,
                    "ned_d": ned_d,
                    # XYD offsets (meters)
                    "x": xyd_x,
                    "y": xyd_y,
                    "z": xyd_d,  # Depth
                    # Signal quality info
                    "rssi": rssi,
                    "integrity": integrity,
                    "accuracy": accuracy,
                    # Attitude (not available for drone)
                    "roll": None,
                    "pitch": None,
                    "yaw": None,
                    # Timestamp
                    "timestamp_ms": ftime,
                    "timestamp": datetime.fromtimestamp(ftime / 1000.0) if ftime > 0 else datetime.now()
                }
                self.drone_data_ready.emit(drone_data)
                # print(f"[WebSocketWorker] Drone {target_id} fix: lat={latitude}, lon={longitude}, rssi={rssi}")

        except Exception as e:
            print(f"[WebSocketWorker] Fix processing error: {e}")
            self.error_occurred.emit(f"Fix processing error: {e}")

    def _process_einfo_message(self, data: dict):
        """
        Process EINFO message (extended info - fix quality)

        Message structure:
        {
          "name": "einfo",
          "data": {
            "id": 3,
            "data": {
              "fix_type": 1  // 0=no fix, 1=GPS fix
            }
          }
        }

        Args:
            data: Parsed message dict
        """
        try:
            device_id = data.get("data", {}).get("id")
            einfo_data = data.get("data", {}).get("data", {})

            # Emit signal with device_id and einfo data
            if device_id is not None:
                self.einfo_received.emit(device_id, einfo_data)

        except Exception as e:
            print(f"[WebSocketWorker] EINFO processing error: {e}")

    def _process_state_message(self, data: dict):
        """
        Process STATE message (UI state updates)

        Message structure:
        {
          "name": "state",
          "data": {
            "id": 3,
            "state": "blink-green"
          }
        }

        Args:
            data: Parsed message dict
        """
        try:
            device_id = data.get("data", {}).get("id")
            state = data.get("data", {}).get("state", "")

            # Emit signal with device_id and state
            if device_id is not None and state:
                self.state_received.emit(device_id, state)

        except Exception as e:
            print(f"[WebSocketWorker] State processing error: {e}")

    def stop(self):
        """
        Stop the WebSocket worker thread
        """
        print("[WebSocketWorker] Stopping...")
        self.running = False
        self.wait()  # Wait for thread to finish
        print("[WebSocketWorker] Stopped")


if __name__ == "__main__":
    """
    Test WebSocket worker standalone
    """
    import sys
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)

    def on_vessel_data(data):
        print(f"\n[TEST] Vessel data received:")
        print(f"  Position: ({data['latitude']:.6f}, {data['longitude']:.6f}, {data['altitude']:.2f}m)")
        print(f"  Attitude: Roll={data['roll']:.2f}, Pitch={data['pitch']:.2f}, Yaw={data['yaw']:.2f}")
        print(f"  Timestamp: {data['timestamp']}")

    def on_status(status):
        print(f"[TEST] Connection status: {status}")

    def on_error(error):
        print(f"[TEST] Error: {error}")

    # Create worker
    worker = WebSocketWorker()
    worker.vessel_data_ready.connect(on_vessel_data)
    worker.connection_status.connect(on_status)
    worker.error_occurred.connect(on_error)

    # Start worker
    print("[TEST] Starting WebSocket worker...")
    worker.start()

    # Run for 30 seconds
    print("[TEST] Running for 30 seconds...")

    from PySide6.QtCore import QTimer
    def stop_test():
        print("\n[TEST] Stopping worker...")
        worker.stop()
        app.quit()

    timer = QTimer()
    timer.timeout.connect(stop_test)
    timer.start(30000)  # 30 seconds

    sys.exit(app.exec())
