"""
TruePixIPCWorker — receives TruePixRow UDP from surveydriver on port 9878.

TruePixRow binary layout (#pragma pack(push,1)):
  B    type            = 0x03
  d    rx_time         Unix seconds (laptop clock)
  I    ping_number
  d    nav_lat_deg
  d    nav_lon_deg
  f    nav_heading_deg
  f    sound_speed_ms
  f    rx_range_m
  H    n_samples       actual samples per side (≤ 4096, R2Sonic uses 4032)
  4096f port_mag       16-bit magnitude values (raw, first n_samples valid)
  4096f stbd_mag       same for starboard

Python format: '=BdIddfffH4096f4096f'  calcsize: 32811 bytes
"""

import socket
import struct
import threading

from PySide6.QtCore import QThread

_FMT  = '=BdIddfffH4096f4096f'
_SIZE = struct.calcsize(_FMT)          # 32811 bytes
_HDR_SIZE = struct.calcsize('=BdIddfffH')  # 43 bytes — fixed header only

_PORT_START = 9    # fields[9..4104]   = port_mag[4096]
_STBD_START = 4105 # fields[4105..8200] = stbd_mag[4096]

print(f"[TruePixIPCWorker] struct size = {_SIZE} bytes")


class TruePixIPCWorker(QThread):
    """
    QThread that receives TruePixRow packets and stores the latest ping.
    Poll with latest() from a QTimer in the main thread.

    Keys returned by latest():
        rx_time        float
        ping_number    int
        nav_lat        float  (deg)
        nav_lon        float  (deg)
        nav_heading    float  (deg)
        sound_speed    float  (m/s)
        rx_range_m     float
        n_samples      int    (samples per side, ≤ 512)
        port_mag       list[float]  length n_samples
        stbd_mag       list[float]  length n_samples
    """

    def __init__(self, ipc_port: int = 9878, parent=None):
        super().__init__(parent)
        self._port    = ipc_port
        self._running = False
        self._lock    = threading.Lock()
        self._data: dict = {}

    def stop(self):
        self._running = False

    def latest(self) -> dict:
        with self._lock:
            return dict(self._data)

    def run(self):
        self._running = True
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(('127.0.0.1', self._port))
            sock.settimeout(0.2)
            print(f"[TruePixIPCWorker] listening on localhost:{self._port}")
            while self._running:
                try:
                    raw, _ = sock.recvfrom(65536)
                except socket.timeout:
                    continue
                if len(raw) < _SIZE:
                    continue
                try:
                    fields = struct.unpack(_FMT, raw[:_SIZE])
                except struct.error:
                    continue
                if fields[0] != 0x03:
                    continue
                n = min(int(fields[8]), 4096)
                with self._lock:
                    self._data = {
                        'rx_time':     fields[1],
                        'ping_number': fields[2],
                        'nav_lat':     fields[3],
                        'nav_lon':     fields[4],
                        'nav_heading': fields[5],
                        'sound_speed': fields[6],
                        'rx_range_m':  fields[7],
                        'n_samples':   n,
                        'port_mag':    list(fields[_PORT_START : _PORT_START + n]),
                        'stbd_mag':    list(fields[_STBD_START : _STBD_START + n]),
                    }
        except OSError as e:
            print(f"[TruePixIPCWorker] socket error: {e}")
        finally:
            sock.close()
            print("[TruePixIPCWorker] stopped")
