"""
StdbinIPCWorker — receives NavSummary UDP packets from surveydriver.exe.

The C++ surveydriver parses STDBIN V3 from the Phins C3 and forwards a
compact 65-byte NavSummary struct to localhost:9876 at ~50 Hz.

This worker stores the latest values in a dict protected by threading.Lock.
The main thread polls the dict via a QTimer (5 Hz) — no per-packet Qt signals.

NavSummary binary layout (little-endian, no padding):
  B  type          = 0x01
  d  timestamp     Unix seconds
  f  heading_deg
  f  roll_deg
  f  pitch_deg
  d  latitude_deg
  d  longitude_deg
  f  altitude_m    positive up
  f  depth_m       positive down (NaN if no external depth sensor)
  I  ins_status1   INS algorithm status word 1
  f  dvl_altitude_m  DVL bottom range (NaN if unavailable)
  f  north_speed_ms
  f  east_speed_ms
  I  counter       STDBIN frame counter

Python format: '=BdfffddffIfffI'  (= → native byte order, no alignment)
"""

import math
import socket
import struct
import threading

from PySide6.QtCore import QThread

_FMT  = '=BdfffddffIfffI'
_SIZE = struct.calcsize(_FMT)  # 65 bytes


class StdbinIPCWorker(QThread):
    """
    QThread that listens on localhost:ipc_port for NavSummary packets from
    surveydriver.exe and stores the latest values in a thread-safe dict.

    Usage:
        worker = StdbinIPCWorker(ipc_port=9876)
        worker.start()
        # ... from QTimer callback:
        nav = worker.latest()
        if nav:
            heading = nav['heading']   # float or None if NaN
    """

    def __init__(self, ipc_port: int = 9876, parent=None):
        super().__init__(parent)
        self._port    = ipc_port
        self._running = False
        self._lock    = threading.Lock()
        self._data: dict = {}

    # ── Public API ─────────────────────────────────────────────────────────────

    def stop(self):
        """Signal the receive loop to exit."""
        self._running = False

    def latest(self) -> dict:
        """
        Thread-safe snapshot of the most recent NavSummary.
        Returns an empty dict if no packet has been received yet.
        Fields that were NaN in the C++ packet are stored as None.
        """
        with self._lock:
            return dict(self._data)

    # ── QThread.run ────────────────────────────────────────────────────────────

    def run(self):
        self._running = True
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(('127.0.0.1', self._port))
            sock.settimeout(0.2)
            print(f"[StdbinIPCWorker] listening on localhost:{self._port}")

            while self._running:
                try:
                    raw, _ = sock.recvfrom(256)
                except socket.timeout:
                    continue

                if len(raw) < _SIZE:
                    continue

                try:
                    (type_, ts,
                     heading, roll, pitch,
                     lat, lon, alt_m, depth_m,
                     ins_status1,
                     dvl_alt_m, north_ms, east_ms,
                     counter) = struct.unpack(_FMT, raw[:_SIZE])
                except struct.error:
                    continue

                if type_ != 0x01:
                    continue

                def _f(v):
                    return None if math.isnan(v) else float(v)

                def _d(v):
                    return None if math.isnan(v) else float(v)

                with self._lock:
                    # Sample-and-hold for DVL fields: keep last valid value
                    # DVL updates at ~5-8 Hz while STDBIN arrives at ~50 Hz,
                    # so most frames have NaN in these fields.
                    prev_depth  = self._data.get('depth_m')
                    prev_dvlalt = self._data.get('dvl_alt_m')
                    new_depth   = _f(depth_m)
                    new_dvlalt  = _f(dvl_alt_m)
                    self._data = {
                        'timestamp':    ts,
                        'heading':      _f(heading),
                        'roll':         _f(roll),
                        'pitch':        _f(pitch),
                        'lat':          _d(lat),
                        'lon':          _d(lon),
                        'alt_m':        _f(alt_m),
                        'depth_m':      new_depth  if new_depth  is not None else prev_depth,
                        'ins_status1':  ins_status1,
                        'dvl_alt_m':    new_dvlalt if new_dvlalt is not None else prev_dvlalt,
                        'north_ms':     _f(north_ms),
                        'east_ms':      _f(east_ms),
                        'counter':      counter,
                    }

        except OSError as e:
            print(f"[StdbinIPCWorker] socket error: {e}")
        finally:
            sock.close()
            print("[StdbinIPCWorker] stopped")
