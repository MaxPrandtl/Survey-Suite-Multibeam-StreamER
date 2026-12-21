import io
import base64
import os
import socket
import struct
import threading

import numpy as np
from PySide6.QtCore import QThread, Signal

try:
    import matplotlib as _matplotlib
    import matplotlib.cm as _cm
    _HAS_MPL = True
except ImportError:
    _HAS_MPL = False

try:
    from PIL import Image as _PILImage
    _HAS_PIL = True
    # Resampling enum moved in Pillow 9+
    try:
        _PIL_BILINEAR = _PILImage.Resampling.BILINEAR
    except AttributeError:
        _PIL_BILINEAR = _PILImage.BILINEAR
except ImportError:
    _HAS_PIL = False
    _PIL_BILINEAR = None

# Upsample factor for display smoothness: each 0.5 m cell is rendered as
# this many pixels × this many pixels (bilinear interpolation).
# Capped so the final image never exceeds _DTM_MAX_PX on either side.
_DTM_UPSAMPLE  = 4    # desired pixels per grid cell
_DTM_MAX_PX    = 1200 # max output pixels on any axis

_HDR_FMT  = '<IIddffiiII'    # 48 bytes — matches DtmBinHeader
_HDR_SIZE = struct.calcsize(_HDR_FMT)
_MAGIC    = 0xD7D7D7D7


class DtmIPCWorker(QThread):
    """
    Listens on UDP port 9881 for DTM-ready notifications from surveydriver.
    Each notification is: 0xD7 + path_string.

    On every notification:
      1. numpy reads the binary grid (~1 ms)
      2. matplotlib+PIL converts to RGBA PNG, encoded as base64 data URI (~5 ms)
      3. emits dtm_ready(data_uri, bounds)

    The main window passes the data URI directly to MapBridge → Leaflet imageOverlay.
    No Flask tile server needed.
    """

    dtm_ready = Signal(str, list, float, float)   # data_uri, bounds, vmin, vmax

    # Colormaps available for selection in the UI
    AVAILABLE_COLORMAPS = [
        ('Jet (arcobaleno)',   'jet_r'),
        ('Viridis',            'viridis_r'),
        ('Plasma',             'plasma_r'),
        ('Blues (blu)',        'Blues'),
        ('Turbo',              'turbo_r'),
        ('Grigio',             'gray_r'),
    ]

    def __init__(self, listen_port: int = 9881, parent=None):
        super().__init__(parent)
        self._port    = listen_port
        self._running = False
        self._colormap = 'jet_r'    # deep = blue/purple, shallow = red/yellow
        self._last_bin_path: str = ''
        self._vmin = None           # None = auto from data
        self._vmax = None
        self._rerender_event = threading.Event()   # set by main thread, consumed in run()

    def set_colormap(self, name: str) -> None:
        """Change colormap; re-render happens in the worker thread (non-blocking)."""
        self._colormap = name
        self._rerender_event.set()

    def set_depth_range(self, vmin, vmax) -> None:
        """Set fixed depth range; re-render happens in the worker thread (non-blocking)."""
        self._vmin = float(vmin) if vmin is not None else None
        self._vmax = float(vmax) if vmax is not None else None
        self._rerender_event.set()

    def load_bin_direct(self, bin_path: str) -> None:
        """Immediately render and display a .bin file without waiting for surveydriver notify.
        Safe to call from any thread."""
        self._last_bin_path = bin_path
        self._rerender_event.set()

    def _rerender(self) -> None:
        """Schedule a re-render on the worker thread (called from any thread)."""
        self._rerender_event.set()

    def run(self):
        self._running = True
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.settimeout(0.5)
        try:
            sock.bind(('127.0.0.1', self._port))
        except OSError as e:
            print(f'[DtmIPCWorker] bind failed on port {self._port}: {e}')
            return

        while self._running:
            # Re-render requested by main thread (colormap / range change)
            if self._rerender_event.is_set():
                self._rerender_event.clear()
                if self._last_bin_path and os.path.isfile(self._last_bin_path):
                    try:
                        result = self._process(self._last_bin_path)
                        if result:
                            data_uri, bounds, vmin, vmax = result
                            self.dtm_ready.emit(data_uri, bounds, vmin, vmax)
                    except Exception as e:
                        print(f'[DtmIPCWorker] re-render error: {e}')

            try:
                data, _ = sock.recvfrom(4096)
            except socket.timeout:
                continue

            if len(data) < 2 or data[0] != 0xD7:
                continue

            bin_path = data[1:].decode('utf-8', errors='replace')
            if not os.path.isfile(bin_path):
                continue

            try:
                self._last_bin_path = bin_path
                result = self._process(bin_path)
                if result:
                    data_uri, bounds, vmin, vmax = result
                    self.dtm_ready.emit(data_uri, bounds, vmin, vmax)
            except Exception as e:
                print(f'[DtmIPCWorker] process error: {e}')

        sock.close()

    def stop(self):
        self._running = False
        self.wait(2000)

    # ── internal ──────────────────────────────────────────────────────────────

    def _process(self, bin_path: str):
        """Read binary DTM grid, return (data_uri, [s,w,n,e]) or None."""
        if not _HAS_MPL:
            print('[DtmIPCWorker] matplotlib not available — pip install matplotlib')
            return None
        if not _HAS_PIL:
            print('[DtmIPCWorker] Pillow not available — pip install Pillow')
            return None

        with open(bin_path, 'rb') as f:
            raw_hdr = f.read(_HDR_SIZE)
            if len(raw_hdr) < _HDR_SIZE:
                return None
            magic, version, origin_lat, origin_lon, dlat, dlon, \
                ix_min, iy_min, width, height = struct.unpack(_HDR_FMT, raw_hdr)

            if magic != _MAGIC or width == 0 or height == 0:
                return None

            n_cells = width * height
            raw_data = f.read(n_cells * 4)
            if len(raw_data) < n_cells * 4:
                return None

        grid = np.frombuffer(raw_data, dtype=np.float32).reshape(height, width).copy()

        valid = grid[np.isfinite(grid)]
        if valid.size == 0:
            return None

        if self._vmin is not None and self._vmax is not None:
            vmin, vmax = self._vmin, self._vmax
        else:
            vmin = float(valid.min())
            vmax = float(valid.max())
            if vmax == vmin:
                vmax = vmin + 1.0

        # Geographic bounds (row 0 = northernmost = iy_max)
        iy_max = iy_min + int(height) - 1
        ix_max = ix_min + int(width)  - 1
        south = origin_lat + iy_min * float(dlat) - float(dlat) / 2.0
        north = origin_lat + iy_max * float(dlat) + float(dlat) / 2.0
        west  = origin_lon + ix_min * float(dlon) - float(dlon) / 2.0
        east  = origin_lon + ix_max * float(dlon) + float(dlon) / 2.0

        # Normalize to [0, 1]
        normed = (grid - vmin) / (vmax - vmin)
        normed = np.clip(normed, 0.0, 1.0)

        # Apply colormap → (H, W, 4) float64 RGBA
        # matplotlib >= 3.7 uses matplotlib.colormaps[]; older uses cm.get_cmap()
        if hasattr(_matplotlib, 'colormaps'):
            cmap = _matplotlib.colormaps[self._colormap]
        else:
            cmap = _cm.get_cmap(self._colormap)
        rgba = cmap(normed)

        # NaN cells → fully transparent
        nan_mask = ~np.isfinite(grid)
        rgba[nan_mask, 3] = 0.0

        # Convert to uint8 RGBA
        rgba8 = (rgba * 255).astype(np.uint8)

        # Upsample for smooth display: each 0.5 m grid cell → _DTM_UPSAMPLE pixels.
        # Cap so the final image never exceeds _DTM_MAX_PX on either side.
        # Underlying grid.bin and GeoTIFF export are unaffected (pure display change).
        img = _PILImage.fromarray(rgba8, 'RGBA')
        long_side = max(int(width), int(height))
        if long_side > 0:
            up = min(_DTM_UPSAMPLE, max(1, _DTM_MAX_PX // long_side))
        else:
            up = 1
        if up > 1:
            img = img.resize((int(width) * up, int(height) * up), _PIL_BILINEAR)

        # Encode as PNG → base64 data URI (no temp file, no Flask)
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        b64 = base64.b64encode(buf.getvalue()).decode('ascii')
        data_uri = f'data:image/png;base64,{b64}'

        return data_uri, [south, west, north, east], vmin, vmax
