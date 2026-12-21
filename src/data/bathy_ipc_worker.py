"""
BathyIPCWorker — receives BathySummary UDP packets from surveydriver.exe.

The C++ surveydriver parses BTH0 from the R2Sonic 2020 and forwards a
2095-byte BathySummary struct to localhost:9877 at the native sonar ping rate
(up to 60 Hz).  This worker stores the latest ping in a thread-safe dict.

The main thread polls via QTimer and does georeferencing + DTM accumulation.
No per-packet Qt signals — same pattern as StdbinIPCWorker.

BathySummary binary layout (native byte order, no padding):
  B    type          = 0x02
  d    rx_time       Unix seconds (laptop clock)
  I    ping_number
  d    nav_lat_deg   from latest STDBIN frame
  d    nav_lon_deg
  f    nav_heading_deg
  f    nav_roll_deg
  f    nav_pitch_deg
  f    sound_speed_ms
  f    rx_range_m
  H    n_beams       number of valid beams (<= 1024)
  1024f beam_depth_m  SLANT RANGE (sonar→seafloor oblique distance, metres); beyond n_beams are zero
                     vertical_depth = slant_range × cos(angle)
                     across_track   = slant_range × sin(angle)
  1024f beam_angle_rad  port < 0, starboard > 0; beyond n_beams are zero

Python format: '=BdIddfffffH1024f1024f'  (= → standard size, no alignment)
calcsize      : 8243 bytes
"""

import math
import socket
import struct
import threading

from PySide6.QtCore import QThread

_FMT  = '=BdIddfffffH1024f1024f'  # 5 floats: heading,roll,pitch,sv,rx_range
_SIZE = struct.calcsize(_FMT)     # 8243 bytes

assert _SIZE == 8243, f"BathySummary size mismatch: {_SIZE}"


class BathyIPCWorker(QThread):
    """
    QThread that listens on localhost:ipc_port for BathySummary packets from
    surveydriver.exe and stores the latest ping in a thread-safe dict.

    Usage:
        worker = BathyIPCWorker(ipc_port=9877)
        worker.start()
        # from QTimer callback:
        ping = worker.latest()
        if ping:
            depths = ping['beam_depths']   # list[float], length n_beams
            angles = ping['beam_angles']   # list[float], length n_beams
            lat    = ping['nav_lat']       # drone lat at ping time
    """

    def __init__(self, ipc_port: int = 9877, parent=None):
        super().__init__(parent)
        self._port    = ipc_port
        self._running = False
        self._lock    = threading.Lock()
        self._data: dict = {}
        self._ping_count = 0

    # ── Public API ─────────────────────────────────────────────────────────────

    def stop(self):
        """Signal the receive loop to exit."""
        self._running = False

    def latest(self) -> dict:
        """
        Thread-safe snapshot of the most recent BathySummary.
        Returns an empty dict if no packet has been received yet.

        Keys:
            rx_time        float  — laptop arrival time (Unix seconds)
            ping_number    int
            nav_lat        float  — drone latitude (deg), 0.0 if no nav
            nav_lon        float  — drone longitude (deg), 0.0 if no nav
            nav_heading    float  — degrees
            nav_roll       float  — degrees
            nav_pitch      float  — degrees
            sound_speed    float  — m/s
            n_beams        int
            beam_depths    list[float]  — length n_beams, positive down (m)
            beam_angles    list[float]  — length n_beams, radians
        """
        with self._lock:
            return dict(self._data)

    def ping_count(self) -> int:
        """Total number of BathySummary packets received so far."""
        return self._ping_count

    # ── QThread.run ────────────────────────────────────────────────────────────

    def run(self):
        self._running = True
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(('127.0.0.1', self._port))
            sock.settimeout(0.2)
            print(f"[BathyIPCWorker] listening on localhost:{self._port}")

            while self._running:
                try:
                    raw, _ = sock.recvfrom(10000)  # BathySummary = 8243 bytes
                except socket.timeout:
                    continue

                if len(raw) < _SIZE:
                    continue

                try:
                    fields = struct.unpack(_FMT, raw[:_SIZE])
                except struct.error:
                    continue

                type_    = fields[0]
                if type_ != 0x02:
                    continue

                rx_time      = fields[1]
                ping_number  = fields[2]
                nav_lat      = fields[3]
                nav_lon      = fields[4]
                nav_heading  = fields[5]
                nav_roll     = fields[6]
                nav_pitch    = fields[7]
                sound_speed  = fields[8]
                rx_range_m   = fields[9]
                n_beams      = fields[10]
                all_depths   = fields[11:1035]   # 1024 floats
                all_angles   = fields[1035:2059] # 1024 floats

                n = min(int(n_beams), 1024)

                with self._lock:
                    self._data = {
                        'rx_time':      rx_time,
                        'ping_number':  ping_number,
                        'nav_lat':      nav_lat,
                        'nav_lon':      nav_lon,
                        'nav_heading':  nav_heading,
                        'nav_roll':     nav_roll,
                        'nav_pitch':    nav_pitch,
                        'sound_speed':  sound_speed,
                        'rx_range_m':   rx_range_m,
                        'n_beams':      n,
                        'beam_depths':  list(all_depths[:n]),
                        'beam_angles':  list(all_angles[:n]),
                    }
                self._ping_count += 1

        except OSError as e:
            print(f"[BathyIPCWorker] socket error: {e}")
        finally:
            sock.close()
            print("[BathyIPCWorker] stopped")
