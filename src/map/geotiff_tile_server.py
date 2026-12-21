"""
GeoTIFF Tile Server
Serves tiles from a GeoTIFF file for Leaflet overlay
"""

import threading
import math
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import io
import struct

# Try to import rasterio/GDAL for GeoTIFF reading
try:
    import rasterio
    from rasterio.warp import calculate_default_transform, reproject, Resampling, transform_bounds
    from rasterio.windows import from_bounds
    from rasterio.crs import CRS
    from affine import Affine
    import numpy as np
    HAS_RASTERIO = True
except ImportError:
    HAS_RASTERIO = False
    print("[GeoTiffTileServer] WARNING: rasterio not installed. Install with: pip install rasterio")

# Try PIL for image generation
try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False
    print("[GeoTiffTileServer] WARNING: PIL not installed. Install with: pip install Pillow")

# Try cmocean for oceanographic colormaps
try:
    import cmocean
    HAS_CMOCEAN = True
except ImportError:
    HAS_CMOCEAN = False
    print("[GeoTiffTileServer] INFO: cmocean not installed - single-band files will render as grayscale")


class TileRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for tile requests"""

    def log_message(self, format, *args):
        """Suppress default logging"""
        pass

    def do_GET(self):
        """Handle GET requests for tiles"""
        parsed = urlparse(self.path)
        path_parts = parsed.path.strip('/').split('/')

        # Handle CORS preflight
        if self.command == 'OPTIONS':
            self.send_response(200)
            self._send_cors_headers()
            self.end_headers()
            return

        # Expected format: /tiles/{z}/{x}/{y}.png or /tiles/{z}/{x}/{y}
        if len(path_parts) >= 4 and path_parts[0] == 'tiles':
            try:
                z = int(path_parts[1])
                x = int(path_parts[2])
                y_str = path_parts[3].replace('.png', '').replace('.jpg', '')
                y = int(y_str)

                # Get tile from server
                tile_data = self.server.tile_server.get_tile(z, x, y)

                if tile_data:
                    self.send_response(200)
                    self.send_header('Content-Type', 'image/png')
                    self.send_header('Content-Length', len(tile_data))
                    self._send_cors_headers()
                    self.end_headers()
                    try:
                        self.wfile.write(tile_data)
                    except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                        # Client closed connection, ignore
                        pass
                else:
                    # Return transparent tile
                    self._send_transparent_tile()

            except (ValueError, IndexError) as e:
                print(f"[TileServer] Error parsing tile request: {e}")
                self._send_transparent_tile()
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                # Client closed connection, ignore
                pass

        # Handle bounds request
        elif parsed.path == '/bounds':
            bounds = self.server.tile_server.get_bounds()
            if bounds:
                import json
                response = json.dumps(bounds).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', len(response))
                self._send_cors_headers()
                self.end_headers()
                self.wfile.write(response)
            else:
                self.send_error(404, 'No GeoTIFF loaded')

        # Handle info request
        elif parsed.path == '/info':
            info = self.server.tile_server.get_info()
            if info:
                import json
                response = json.dumps(info).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', len(response))
                self._send_cors_headers()
                self.end_headers()
                self.wfile.write(response)
            else:
                self.send_error(404, 'No GeoTIFF loaded')

        else:
            self.send_error(404, 'Not found')

    def _send_cors_headers(self):
        """Send CORS headers to allow cross-origin requests"""
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def _send_transparent_tile(self):
        """Send a transparent 256x256 PNG tile"""
        if HAS_PIL:
            img = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
            buffer = io.BytesIO()
            img.save(buffer, format='PNG')
            tile_data = buffer.getvalue()

            self.send_response(200)
            self.send_header('Content-Type', 'image/png')
            self.send_header('Content-Length', len(tile_data))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(tile_data)
        else:
            self.send_error(204, 'No content')


class GeoTiffTileServer:
    """
    Tile server for GeoTIFF files.
    Reads a GeoTIFF and serves tiles in XYZ format for Leaflet.
    """

    TILE_SIZE = 256

    def __init__(self, port: int = 8765):
        """
        Initialize tile server.

        Args:
            port: HTTP port to serve tiles on
        """
        self.port = port
        self.geotiff_path = None
        self.dataset = None
        self.bounds = None  # [west, south, east, north] in EPSG:4326
        self.server = None
        self.server_thread = None
        self.running = False

        # Cache for tiles
        self._tile_cache = {}
        self._max_cache_size = 500

        # Band statistics for consistent normalization across tiles
        self._band_stats = []

        # Resolution and zoom info
        self._resolution_m = 0
        self._max_native_zoom = 15

        # Incremented every time colormap or depth range changes so Leaflet
        # is forced to re-fetch tiles rather than use its browser cache.
        self._tile_version = 0

        # Colormap for single-band rendering (e.g. bathymetry)
        # Set automatically on load; can be changed via set_colormap()
        self._colormap = None

        # Fixed depth range for single-band normalization (None = auto min/max from data)
        # Set via set_depth_range(vmin, vmax), e.g. (-4.0, 0.0) for 0→-4m absolute scale
        self._fixed_depth_range = None

        # True when the loaded raster uses negative-depth convention (e.g. -4.0 = 4m deep)
        # Normalization is inverted so that shallow always maps to 0 and deep to 1,
        # keeping jet_r (or any user-selected colormap) consistent across DTM + orthomosaics.
        self._negative_convention = False

        print(f"[GeoTiffTileServer] Initialized on port {port}")
        print(f"[GeoTiffTileServer] rasterio available: {HAS_RASTERIO}, PIL available: {HAS_PIL}")

    def load_geotiff(self, filepath: str) -> bool:
        """
        Load a GeoTIFF file.

        Args:
            filepath: Path to the GeoTIFF file

        Returns:
            True if loaded successfully
        """
        if not HAS_RASTERIO:
            print("[GeoTiffTileServer] ERROR: rasterio not installed")
            return False

        filepath = Path(filepath)
        if not filepath.exists():
            print(f"[GeoTiffTileServer] ERROR: File not found: {filepath}")
            return False

        try:
            # Close existing dataset
            if self.dataset:
                self.dataset.close()

            # Open new dataset
            self.dataset = rasterio.open(filepath)
            self.geotiff_path = filepath

            # Get bounds in EPSG:4326 (lat/lon)
            bounds = self.dataset.bounds
            crs = self.dataset.crs

            print(f"[GeoTiffTileServer] Loaded: {filepath.name}")
            print(f"[GeoTiffTileServer] CRS: {crs}")
            print(f"[GeoTiffTileServer] Size: {self.dataset.width}x{self.dataset.height}")
            print(f"[GeoTiffTileServer] Bands: {self.dataset.count}")
            print(f"[GeoTiffTileServer] Data type: {self.dataset.dtypes[0]}")
            print(f"[GeoTiffTileServer] Bounds (native): {bounds}")

            # Transform bounds to EPSG:4326 if needed
            if crs and crs.to_epsg() != 4326:
                self.bounds = transform_bounds(crs, 'EPSG:4326', *bounds)
            else:
                self.bounds = [bounds.left, bounds.bottom, bounds.right, bounds.top]

            print(f"[GeoTiffTileServer] Bounds (WGS84): {self.bounds}")

            # Calculate pixel resolution in meters (approximate)
            # For EPSG:3857, resolution is in meters
            # For EPSG:4326, we need to convert
            transform = self.dataset.transform
            pixel_size_x = abs(transform.a)  # pixel width
            pixel_size_y = abs(transform.e)  # pixel height

            if crs and crs.to_epsg() == 3857:
                # Already in meters
                self._resolution_m = (pixel_size_x + pixel_size_y) / 2
            elif crs and crs.to_epsg() == 4326:
                # Approximate conversion from degrees to meters at equator
                self._resolution_m = ((pixel_size_x + pixel_size_y) / 2) * 111320
            else:
                # Assume meters for projected CRS
                self._resolution_m = (pixel_size_x + pixel_size_y) / 2

            # Calculate maximum native zoom level based on resolution
            # At zoom 0, world is 256 pixels, at zoom z it's 256 * 2^z pixels
            # Earth circumference ~40075km, so at zoom z, 1 pixel = 40075000 / (256 * 2^z) meters
            # We want 1 pixel >= resolution_m, so 2^z <= 40075000 / (256 * resolution_m)
            if self._resolution_m > 0:
                max_native_zoom = int(math.log2(40075000 / (256 * self._resolution_m)))
                self._max_native_zoom = min(max(max_native_zoom, 1), 23)  # Clamp between 1 and 23
            else:
                self._max_native_zoom = 18

            print(f"[GeoTiffTileServer] Resolution: ~{self._resolution_m:.1f}m/pixel")
            print(f"[GeoTiffTileServer] Max native zoom: {self._max_native_zoom}")

            # Calculate global statistics for consistent normalization
            self._band_stats = []
            print("[GeoTiffTileServer] Calculating band statistics...")

            # Read a sample of the data for statistics
            sample_size = min(1000, self.dataset.width, self.dataset.height)
            step_x = max(1, self.dataset.width // sample_size)
            step_y = max(1, self.dataset.height // sample_size)

            sample_data = self.dataset.read(
                out_shape=(self.dataset.count,
                          max(1, self.dataset.height // step_y),
                          max(1, self.dataset.width // step_x))
            )

            is_single_band = self.dataset.count == 1

            for i in range(min(self.dataset.count, 4)):
                band = sample_data[i].astype(np.float32).flatten()
                band = np.nan_to_num(band, nan=0, posinf=0, neginf=0)

                # Get nodata value if available
                nodata = self.dataset.nodata
                if nodata is not None:
                    valid_data = band[(band != nodata) & (band != 0)]
                else:
                    valid_data = band[band != 0]

                if len(valid_data) > 0:
                    if is_single_band:
                        if self._fixed_depth_range is not None:
                            # Use fixed absolute range (e.g. -4.0 to 0.0 for bathymetry)
                            vmin, vmax = self._fixed_depth_range
                            print(f"[GeoTiffTileServer] Band {i+1}: fixed range [{vmin:.2f}, {vmax:.2f}]")
                        else:
                            data_min = float(valid_data.min())
                            data_max = float(valid_data.max())
                            # Anchor the range at 0 so colormap always starts at sea surface:
                            # negative values (depth below sea level) → vmax=0, vmin=data_min
                            # positive values (positive depth convention) → vmin=0, vmax=data_max
                            if data_min < 0:
                                vmin, vmax = data_min, min(0.0, data_max)
                            else:
                                vmin, vmax = max(0.0, data_min), data_max
                            print(f"[GeoTiffTileServer] Band {i+1}: data=[{data_min:.2f},{data_max:.2f}] → anchored range [{vmin:.2f},{vmax:.2f}]")
                        self._negative_convention = (vmin < 0)
                        print(f"[GeoTiffTileServer] Depth convention: {'negative' if self._negative_convention else 'positive'}")
                        self._band_stats.append((vmin, vmax))
                    else:
                        # For multi-band (RGB/RGBA): use percentile stretch to handle outliers
                        p2 = np.percentile(valid_data, 2)
                        p98 = np.percentile(valid_data, 98)
                        self._band_stats.append((p2, p98))
                        print(f"[GeoTiffTileServer] Band {i+1}: p2={p2:.2f}, p98={p98:.2f} (percentile stretch)")
                else:
                    self._band_stats.append((0, 255))
                    print(f"[GeoTiffTileServer] Band {i+1}: no valid data, using defaults")

            # Auto-assign colormap for single-band rasters (e.g. bathymetry)
            # RdBu_r: blue = deep (low values / most negative), red = shallow (high values / least negative)
            if self.dataset.count == 1:
                try:
                    import matplotlib
                    self._colormap = matplotlib.colormaps['jet_r']
                    print("[GeoTiffTileServer] Single-band raster: colormap = jet_r (red=shallow, blue=deep)")
                except Exception:
                    if HAS_CMOCEAN:
                        self._colormap = cmocean.cm.deep
                        print("[GeoTiffTileServer] Single-band raster: colormap = cmocean.deep (fallback)")
                    else:
                        self._colormap = None
                        print("[GeoTiffTileServer] Single-band raster: using grayscale")
            else:
                self._colormap = None

            # Clear tile cache to force regeneration with new normalization
            self._tile_cache.clear()
            print(f"[GeoTiffTileServer] Tile cache cleared")

            return True

        except Exception as e:
            print(f"[GeoTiffTileServer] ERROR loading GeoTIFF: {e}")
            import traceback
            traceback.print_exc()
            return False

    def get_bounds(self) -> dict:
        """
        Get the bounds of the loaded GeoTIFF.

        Returns:
            Dict with bounds in EPSG:4326: {west, south, east, north, center, max_native_zoom}
        """
        if not self.bounds:
            return None

        west, south, east, north = self.bounds
        return {
            'west': west,
            'south': south,
            'east': east,
            'north': north,
            'center': [(south + north) / 2, (west + east) / 2],
            'max_native_zoom': self._max_native_zoom
        }

    def get_info(self) -> dict:
        """
        Get information about the loaded GeoTIFF.

        Returns:
            Dict with file info
        """
        if not self.dataset:
            return None

        return {
            'filename': self.geotiff_path.name if self.geotiff_path else None,
            'width': self.dataset.width,
            'height': self.dataset.height,
            'crs': str(self.dataset.crs),
            'bands': self.dataset.count,
            'dtype': str(self.dataset.dtypes[0]),
            'bounds': self.get_bounds(),
            'resolution_m': self._resolution_m,
            'max_native_zoom': self._max_native_zoom
        }

    def get_max_native_zoom(self) -> int:
        """Get the maximum native zoom level for this GeoTIFF."""
        return self._max_native_zoom

    def get_depth_range(self):
        """
        Return (vmin, vmax) for the single-band colormap normalization,
        or None if no single-band stats are available.
        """
        if self._band_stats:
            return self._band_stats[0]
        return None

    def set_colormap(self, name: str):
        """
        Set the colormap for single-band rendering.

        Args:
            name: cmocean colormap name (e.g. 'deep', 'haline', 'thermal')
                  or matplotlib name (e.g. 'Blues_r', 'viridis').
                  Pass None to revert to grayscale.
        """
        if name is None:
            self._colormap = None
        elif HAS_CMOCEAN and hasattr(cmocean.cm, name):
            self._colormap = getattr(cmocean.cm, name)
        else:
            try:
                import matplotlib
                self._colormap = matplotlib.colormaps[name]
            except Exception:
                print(f"[GeoTiffTileServer] Unknown colormap '{name}', keeping current")
                return
        self._tile_cache.clear()
        self._tile_version += 1
        print(f"[GeoTiffTileServer] Colormap set to '{name}', cache cleared (v{self._tile_version})")

    def set_depth_range(self, vmin: float, vmax: float):
        """
        Set a fixed normalization range for single-band rasters.

        Args:
            vmin: Minimum value (e.g. -4.0 for deepest)
            vmax: Maximum value (e.g. 0.0 for sea surface)

        Call with (None, None) to revert to auto min/max from data.
        """
        if vmin is None or vmax is None:
            self._fixed_depth_range = None
            print("[GeoTiffTileServer] Depth range: auto (min/max from data)")
        else:
            self._fixed_depth_range = (float(vmin), float(vmax))
            print(f"[GeoTiffTileServer] Depth range fixed: [{vmin}, {vmax}]")
        # Reload stats if a file is already open
        if self.dataset:
            self.load_geotiff(str(self.geotiff_path))
            self._tile_version += 1

    def get_tile(self, z: int, x: int, y: int) -> bytes:
        """
        Get a tile at the specified coordinates.

        Args:
            z: Zoom level
            x: Tile X coordinate
            y: Tile Y coordinate

        Returns:
            PNG image bytes or None if tile is outside bounds
        """
        if not self.dataset or not HAS_PIL:
            return None

        # Check cache
        cache_key = (z, x, y)
        if cache_key in self._tile_cache:
            return self._tile_cache[cache_key]

        try:
            # Calculate tile bounds in EPSG:4326
            tile_bounds = self._tile_bounds(z, x, y)

            # Check if tile intersects with GeoTIFF bounds
            if not self._bounds_intersect(tile_bounds, self.bounds):
                return None

            # Read tile data from GeoTIFF
            tile_data = self._read_tile(tile_bounds)

            if tile_data is not None:
                # Cache the tile
                if len(self._tile_cache) >= self._max_cache_size:
                    # Remove oldest entries
                    keys_to_remove = list(self._tile_cache.keys())[:100]
                    for key in keys_to_remove:
                        del self._tile_cache[key]

                self._tile_cache[cache_key] = tile_data

            return tile_data

        except Exception as e:
            print(f"[GeoTiffTileServer] Error generating tile {z}/{x}/{y}: {e}")
            return None

    def _tile_bounds(self, z: int, x: int, y: int) -> tuple:
        """
        Calculate tile bounds in EPSG:4326.

        Returns:
            (west, south, east, north) in degrees
        """
        n = 2 ** z

        # Calculate longitude
        west = x / n * 360.0 - 180.0
        east = (x + 1) / n * 360.0 - 180.0

        # Calculate latitude (Web Mercator to WGS84)
        north_rad = math.atan(math.sinh(math.pi * (1 - 2 * y / n)))
        south_rad = math.atan(math.sinh(math.pi * (1 - 2 * (y + 1) / n)))

        north = math.degrees(north_rad)
        south = math.degrees(south_rad)

        return (west, south, east, north)

    def _bounds_intersect(self, bounds1: tuple, bounds2: list) -> bool:
        """Check if two bounding boxes intersect."""
        west1, south1, east1, north1 = bounds1
        west2, south2, east2, north2 = bounds2

        return not (east1 < west2 or west1 > east2 or north1 < south2 or south1 > north2)

    def _read_tile(self, tile_bounds: tuple) -> bytes:
        """
        Read a tile from the GeoTIFF using proper reprojection.

        Args:
            tile_bounds: (west, south, east, north) in EPSG:4326

        Returns:
            PNG image bytes
        """
        west, south, east, north = tile_bounds

        try:
            # Target CRS for web maps (Web Mercator / EPSG:3857)
            web_mercator = CRS.from_epsg(3857)

            # Convert tile bounds from EPSG:4326 to EPSG:3857
            tile_bounds_3857 = transform_bounds('EPSG:4326', web_mercator, west, south, east, north)
            t_west, t_south, t_east, t_north = tile_bounds_3857

            # Calculate the transform for the output tile (256x256 pixels)
            tile_width = t_east - t_west
            tile_height = t_north - t_south

            dst_transform = Affine(
                tile_width / self.TILE_SIZE, 0, t_west,
                0, -tile_height / self.TILE_SIZE, t_north
            )

            # Limit bands to read (max 4 for RGBA)
            num_bands = min(self.dataset.count, 4)

            # Create output array for all bands at once
            dst_data = np.zeros((num_bands, self.TILE_SIZE, self.TILE_SIZE), dtype=np.float32)

            # Choose resampling based on scale factor:
            # - downsampling (many source pixels → 256px tile): lanczos is sharpest
            # - upsampling (few source pixels → 256px tile): cubic avoids blocky artefacts
            src_pixel_width = (t_east - t_west) / self.TILE_SIZE / abs(self.dataset.transform.a or 1)
            if self.dataset.crs and self.dataset.crs.to_epsg() == 4326:
                # Convert source pixel size from degrees to Web Mercator metres
                src_pixel_width *= 111320
            resampling = Resampling.lanczos if src_pixel_width > 1.5 else Resampling.cubic

            # Reproject all bands at once for efficiency
            reproject(
                source=rasterio.band(self.dataset, tuple(range(1, num_bands + 1))),
                destination=dst_data,
                src_transform=self.dataset.transform,
                src_crs=self.dataset.crs,
                dst_transform=dst_transform,
                dst_crs=web_mercator,
                resampling=resampling,
                dst_nodata=0
            )

            # Check if tile has any valid data
            if np.all(dst_data == 0):
                return None

            # Normalize each band to 0-255 using global statistics
            normalized_bands = []
            nodata = self.dataset.nodata

            for i in range(num_bands):
                band = dst_data[i].astype(np.float32)

                # Handle NaN and infinite values
                band = np.nan_to_num(band, nan=0, posinf=0, neginf=0)

                # Create mask for valid data
                if nodata is not None:
                    valid_mask = (band != 0) & (band != nodata)
                else:
                    valid_mask = band != 0

                # Use global statistics for normalization
                if i < len(self._band_stats):
                    p2, p98 = self._band_stats[i]
                    if p98 > p2:
                        # Normalize so that shallow always maps to 0 (RED with jet_r)
                        # and deep always maps to 1 (BLUE with jet_r).
                        # Negative convention (e.g. -4 to 0): invert so vmax(0=shallow)→0
                        # Positive convention (e.g. 0 to +4): normal so vmin(0=shallow)→0
                        if self._negative_convention:
                            normalized = np.clip((p98 - band) / (p98 - p2) * 255, 0, 255)
                        else:
                            normalized = np.clip((band - p2) / (p98 - p2) * 255, 0, 255)
                        # Keep zeros as zeros (nodata)
                        normalized = np.where(valid_mask, normalized, 0)
                        band = normalized
                    elif np.any(valid_mask) and band[valid_mask].max() > 0:
                        band = np.clip(band / band[valid_mask].max() * 255, 0, 255)

                normalized_bands.append(band.astype(np.uint8))

            # Create image from normalized bands
            if len(normalized_bands) >= 3:
                # RGB or RGBA
                rgb = np.stack(normalized_bands[:3], axis=-1)

                # Create alpha channel based on data presence
                # A pixel is transparent only if ALL RGB values are 0
                alpha = np.where(
                    (rgb[:, :, 0] > 0) | (rgb[:, :, 1] > 0) | (rgb[:, :, 2] > 0),
                    255, 0
                ).astype(np.uint8)

                if len(normalized_bands) >= 4:
                    # Use existing alpha if available, but respect nodata
                    existing_alpha = normalized_bands[3]
                    alpha = np.where(
                        (rgb[:, :, 0] > 0) | (rgb[:, :, 1] > 0) | (rgb[:, :, 2] > 0),
                        existing_alpha,
                        0
                    ).astype(np.uint8)

                img_data = np.dstack([rgb, alpha])
            else:
                # Single-band: apply colormap if available, otherwise grayscale
                gray = normalized_bands[0]
                valid_mask = gray > 0
                alpha = np.where(valid_mask, 255, 0).astype(np.uint8)

                if self._colormap is not None:
                    # Normalize 0-255 → 0.0-1.0 and apply colormap
                    # cmocean/matplotlib colormaps return float (H,W,4) in range 0-1
                    gray_01 = gray.astype(np.float32) / 255.0
                    colored = (self._colormap(gray_01) * 255).astype(np.uint8)
                    colored[:, :, 3] = alpha  # override alpha with nodata mask
                    img_data = colored
                else:
                    img_data = np.stack([gray, gray, gray, alpha], axis=-1)

            # Create PIL image
            img = Image.fromarray(img_data, mode='RGBA')

            # Save to bytes - compress_level=1 is much faster with negligible size difference
            buffer = io.BytesIO()
            img.save(buffer, format='PNG', compress_level=1)
            return buffer.getvalue()

        except Exception as e:
            # Log error for debugging
            import traceback
            print(f"[GeoTiffTileServer] Error in _read_tile: {e}")
            traceback.print_exc()
            return None

    def start(self):
        """Start the tile server in a background thread."""
        if self.running:
            print("[GeoTiffTileServer] Server already running")
            return

        try:
            self.server = HTTPServer(('localhost', self.port), TileRequestHandler)
            self.server.tile_server = self

            self.server_thread = threading.Thread(target=self._serve_forever, daemon=True)
            self.server_thread.start()

            self.running = True
            print(f"[GeoTiffTileServer] Server started on http://localhost:{self.port}")

        except Exception as e:
            print(f"[GeoTiffTileServer] ERROR starting server: {e}")

    def _serve_forever(self):
        """Server loop running in background thread."""
        try:
            self.server.serve_forever()
        except Exception as e:
            print(f"[GeoTiffTileServer] Server error: {e}")

    def stop(self):
        """Stop the tile server without blocking the caller."""
        self.running = False

        if self.server:
            # shutdown() blocks until serve_forever() exits — run it in a daemon
            # thread so closeEvent is not held up if the server is mid-request.
            _srv = self.server
            self.server = None
            t = threading.Thread(target=_srv.shutdown, daemon=True)
            t.start()
            t.join(timeout=1.5)

        if self.dataset:
            self.dataset.close()
            self.dataset = None

        self._tile_cache.clear()
        self._band_stats = []
        print("[GeoTiffTileServer] Server stopped")

    def get_tile_url(self) -> str:
        """Get the tile URL pattern for Leaflet, versioned to bust browser cache on colormap changes."""
        return f"http://localhost:{self.port}/tiles/{{z}}/{{x}}/{{y}}.png?v={self._tile_version}"

    def get_bounds_url(self) -> str:
        """Get the URL for bounds endpoint."""
        return f"http://localhost:{self.port}/bounds"
