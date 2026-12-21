"""
RecordingController — sends recording commands to surveydriver.exe via UDP.

Commands (1 byte + optional payload):
  START      → b'S' + base_path_utf8
  PAUSE      → b'P'
  RESUME     → b'R'
  STOP       → b'T'
  SET_LEVER  → b'L' + struct.pack('<fff', x_m, y_m, z_m)

The surveydriver listens on localhost:9880 (configurable).
"""

import socket
import struct


class RecordingController:
    def __init__(self, control_port: int = 9880):
        self._port = control_port
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def start(self, base_path: str) -> None:
        """Tell surveydriver to open base_path.raw and base_path.h5."""
        payload = b'S' + base_path.encode('utf-8')
        self._send(payload)
        print(f"[RecordingController] START → {base_path}")

    def split(self, base_path: str) -> None:
        """Roll recording to a new part: surveydriver closes the current
        raw/h5/wc and reopens at base_path, leaving the live DTM untouched."""
        payload = b'Q' + base_path.encode('utf-8')
        self._send(payload)
        print(f"[RecordingController] SPLIT → {base_path}")

    def new_dtm_session(self, grid_bin_path: str) -> None:
        """Tell surveydriver to reset the DTM grid and write to grid_bin_path."""
        payload = b'N' + grid_bin_path.encode('utf-8')
        self._send(payload)
        print(f"[RecordingController] NEW_DTM → {grid_bin_path}")

    def append_dtm_session(self, grid_bin_path: str) -> None:
        """Tell surveydriver to load existing grid.bin and continue accumulating."""
        payload = b'A' + grid_bin_path.encode('utf-8')
        self._send(payload)
        print(f"[RecordingController] APPEND_DTM → {grid_bin_path}")

    def pause_dtm(self) -> None:
        """Suspend DTM accumulation without clearing the grid."""
        self._send(b'X')
        print("[RecordingController] PAUSE_DTM")

    def resume_dtm(self) -> None:
        """Resume DTM accumulation after a pause."""
        self._send(b'Y')
        print("[RecordingController] RESUME_DTM")

    def set_lever_arms(self, x_m: float, y_m: float, z_m: float) -> None:
        """Send lever arm offsets (transducer → Phins, in metres) to surveydriver."""
        payload = b'L' + struct.pack('<fff', x_m, y_m, z_m)
        self._send(payload)
        print(f"[RecordingController] SET_LEVER x={x_m:.3f} y={y_m:.3f} z={z_m:.3f}")

    def pause(self) -> None:
        self._send(b'P')
        print("[RecordingController] PAUSE")

    def resume(self) -> None:
        self._send(b'R')
        print("[RecordingController] RESUME")

    def stop(self) -> None:
        self._send(b'T')
        print("[RecordingController] STOP")

    def _send(self, payload: bytes) -> None:
        try:
            self._sock.sendto(payload, ('127.0.0.1', self._port))
        except OSError as e:
            print(f"[RecordingController] send error: {e}")

    def close(self) -> None:
        self._sock.close()
