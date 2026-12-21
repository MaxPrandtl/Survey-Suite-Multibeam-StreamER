"""
AcousticIPCWorker — receives AcousticImg UDP from surveydriver on port 9879.

AcousticImg binary layout (#pragma pack(push,1)):
  B       type            = 0x04
  d       rx_time
  I       ping_number
  d       nav_lat_deg
  d       nav_lon_deg
  f       nav_heading_deg
  f       sound_speed_ms
  f       rx_range_m
  H       n_beams         actual beam count (≤ 256)
  H       n_bins          actual bin count sent (≤ 200)
  256f    beam_angles_rad per-beam angles (indices beyond n_beams are zero)
  51200B  image[256 × 200]  8-bit magnitude, row-major [beam × bin]

Header format  : '=BdIddfffHH256f'  calcsize: 1069
Image bytes    : 256 × 200 = 51200
Total packet   : 52269 bytes
"""

import struct
import socket
import threading

import numpy as np
from PySide6.QtCore import QThread

_FMT_HDR  = '=BdIddfffHH256f'
_SIZE_HDR = struct.calcsize(_FMT_HDR)   # 1069
_N_BEAMS  = 256
_N_BINS   = 200
_IMG_BYTES = _N_BEAMS * _N_BINS         # 51200
_SIZE_TOTAL = _SIZE_HDR + _IMG_BYTES    # 52269

assert _SIZE_HDR == 1069, f"AcousticImg header size mismatch: {_SIZE_HDR}"


class AcousticIPCWorker(QThread):
    """
    QThread that receives AcousticImg packets and stores the latest ping.
    Poll with latest() from a QTimer in the main thread.

    Keys returned by latest():
        rx_time        float
        ping_number    int
        nav_lat        float  (deg)
        nav_lon        float  (deg)
        nav_heading    float  (deg)
        sound_speed    float  (m/s)
        rx_range_m     float
        n_beams        int    (≤ 256)
        n_bins         int    (≤ 200)
        beam_angles    list[float]  radians, length n_beams
        image          np.ndarray  uint8, shape (n_beams, n_bins)
    """

    def __init__(self, ipc_port: int = 9879, parent=None):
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
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 128 * 1024)
            print(f"[AcousticIPCWorker] listening on localhost:{self._port}")
            while self._running:
                try:
                    raw, _ = sock.recvfrom(65536)
                except socket.timeout:
                    continue
                if len(raw) < _SIZE_TOTAL:
                    continue

                # Unpack header fields
                try:
                    fields = struct.unpack(_FMT_HDR, raw[:_SIZE_HDR])
                except struct.error:
                    continue
                if fields[0] != 0x04:
                    continue

                n_beams = min(int(fields[8]),  _N_BEAMS)
                n_bins  = min(int(fields[9]),  _N_BINS)
                angles  = list(fields[10 : 10 + n_beams])  # fields[10..265]

                # Image: raw bytes after header, reshape to [N_BEAMS × N_BINS]
                img_raw = np.frombuffer(raw[_SIZE_HDR : _SIZE_HDR + _IMG_BYTES],
                                        dtype=np.uint8)
                img = img_raw.reshape(_N_BEAMS, _N_BINS)[:n_beams, :n_bins].copy()

                with self._lock:
                    self._data = {
                        'rx_time':     fields[1],
                        'ping_number': fields[2],
                        'nav_lat':     fields[3],
                        'nav_lon':     fields[4],
                        'nav_heading': fields[5],
                        'sound_speed': fields[6],
                        'rx_range_m':  fields[7],
                        'n_beams':     n_beams,
                        'n_bins':      n_bins,
                        'beam_angles': angles,
                        'image':       img,
                    }
        except OSError as e:
            print(f"[AcousticIPCWorker] socket error: {e}")
        finally:
            sock.close()
            print("[AcousticIPCWorker] stopped")
