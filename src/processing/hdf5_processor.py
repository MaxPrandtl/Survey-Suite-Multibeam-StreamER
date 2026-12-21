"""
hdf5_processor.py
Reads a mission HDF5 file produced by surveydriver, georeferences all BTH0
beams (heading + roll + pitch rotation), and grids the result into a regular
2.5D surface suitable for 3D visualization and GeoTIFF export.
"""

import numpy as np

try:
    import h5py
    _HAS_H5PY = True
except ImportError:
    _HAS_H5PY = False

try:
    from scipy.interpolate import griddata as _scipy_griddata
    _HAS_SCIPY = True
except ImportError:
    _HAS_SCIPY = False


# ── public dataclass-like container ───────────────────────────────────────────

class BathyGrid:
    """Result of process(): a regular lat/lon grid with mean depths."""

    def __init__(self):
        self.lat_grid   = None   # 2D ndarray, shape (nrows, ncols)
        self.lon_grid   = None
        self.depth_grid = None   # 2D ndarray, NaN where no data
        self.lat_min = self.lat_max = 0.0
        self.lon_min = self.lon_max = 0.0
        self.resolution_m = 0.1
        self.n_pings  = 0
        self.n_points = 0        # total valid beam-hits after filtering


# ── shared gridding kernel ────────────────────────────────────────────────────

def grid_points(all_lat: np.ndarray, all_lon: np.ndarray, all_depth: np.ndarray,
                n_pings: int, mean_lat: float,
                resolution_m: float = 0.1,
                fill_gaps: bool = False,
                progress_cb=None) -> "BathyGrid":
    """
    Grid a flat list of (lat, lon, depth) beam hits into a regular BathyGrid.
    Shared between the HDF5 and raw processing paths.

    Parameters
    ----------
    all_lat/lon/depth : 1D float arrays, pre-filtered (positive depths only)
    n_pings           : original ping count (stored in result for reference)
    mean_lat          : mean latitude for lon-metre conversion
    """
    def _pg(f):
        if progress_cb: progress_cb(f)

    ok = all_depth > 0.0
    all_lat, all_lon, all_depth = all_lat[ok], all_lon[ok], all_depth[ok]

    if all_lat.size == 0:
        raise ValueError("No valid beams after depth filter")

    _pg(0.1)

    M_PER_DEG_LAT = 111320.0
    M_PER_DEG_LON = 111320.0 * np.cos(np.radians(mean_lat))

    dlat = resolution_m / M_PER_DEG_LAT
    dlon = resolution_m / M_PER_DEG_LON

    lat_min, lat_max = float(all_lat.min()), float(all_lat.max())
    lon_min, lon_max = float(all_lon.min()), float(all_lon.max())

    n_rows = max(2, int(np.ceil((lat_max - lat_min) / dlat)) + 1)
    n_cols = max(2, int(np.ceil((lon_max - lon_min) / dlon)) + 1)

    ix = np.clip(np.floor((all_lon - lon_min) / dlon).astype(np.int32), 0, n_cols - 1)
    iy = np.clip(np.floor((all_lat - lat_min) / dlat).astype(np.int32), 0, n_rows - 1)

    depth_sum = np.zeros((n_rows, n_cols), dtype=np.float64)
    count     = np.zeros((n_rows, n_cols), dtype=np.int32)
    np.add.at(depth_sum, (iy, ix), all_depth)
    np.add.at(count,     (iy, ix), 1)

    depth_mean = np.full((n_rows, n_cols), np.nan, dtype=np.float32)
    mask = count > 0
    depth_mean[mask] = (depth_sum[mask] / count[mask]).astype(np.float32)

    _pg(0.7)

    if fill_gaps and _HAS_SCIPY and np.sum(mask) > 10:
        lats_g = lat_min + np.arange(n_rows) * dlat
        lons_g = lon_min + np.arange(n_cols) * dlon
        lon_mg, lat_mg = np.meshgrid(lons_g, lats_g)
        ki, kj = np.where(mask)
        pts  = np.column_stack([lon_mg[ki, kj], lat_mg[ki, kj]])
        vals = depth_mean[ki, kj]
        ui, uj = np.where(~mask)
        if ui.size > 0:
            query = np.column_stack([lon_mg[ui, uj], lat_mg[ui, uj]])
            interp = _scipy_griddata(pts, vals, query, method='linear')
            fin = np.isfinite(interp)
            depth_mean[ui[fin], uj[fin]] = interp[fin].astype(np.float32)

    _pg(0.9)

    lats_1d = lat_min + np.arange(n_rows) * dlat
    lons_1d = lon_min + np.arange(n_cols) * dlon
    lon_grid_2d, lat_grid_2d = np.meshgrid(lons_1d, lats_1d)

    result = BathyGrid()
    result.lat_grid     = lat_grid_2d
    result.lon_grid     = lon_grid_2d
    result.depth_grid   = depth_mean
    result.lat_min      = lat_min
    result.lat_max      = lat_max
    result.lon_min      = lon_min
    result.lon_max      = lon_max
    result.resolution_m = resolution_m
    result.n_pings      = n_pings
    result.n_points     = int(all_lat.size)

    _pg(1.0)
    return result


# ── main entry point ──────────────────────────────────────────────────────────

def process(h5_path: str,
            resolution_m: float = 0.1,
            max_angle_deg: float = 65.0,
            fill_gaps: bool = False,
            progress_cb=None) -> BathyGrid:
    """
    Load HDF5 mission file and return a gridded BathyGrid.

    Parameters
    ----------
    h5_path       : path to .h5 file
    resolution_m  : grid cell size in metres
    max_angle_deg : discard beams beyond this nadir angle (quality filter)
    progress_cb   : optional callable(fraction 0-1) for progress updates
    """
    if not _HAS_H5PY:
        raise ImportError("h5py not installed — pip install h5py")

    def _prog(f):
        if progress_cb:
            progress_cb(f)

    _prog(0.0)

    with h5py.File(h5_path, "r") as f:
        nav_ts  = f["/navigation/timestamps"][:]
        nav_lat = f["/navigation/latitude"][:]
        nav_lon = f["/navigation/longitude"][:]
        nav_hdg = f["/navigation/heading_deg"][:]
        nav_rol = f["/navigation/roll_deg"][:]
        nav_pit = f["/navigation/pitch_deg"][:]

        ping_ts     = f["/bathymetry/rx_timestamps"][:]
        beam_angles = f["/bathymetry/beam_angles"][:]    # [n_pings × n_beams], radians
        beam_slant  = f["/bathymetry/beam_depths"][:]    # [n_pings × n_beams], slant range m
        beam_qual   = f["/bathymetry/beam_quality"][:] if "beam_quality" in f["/bathymetry"] else None
        n_pts_arr   = f["/bathymetry/n_points"][:]      if "n_points"     in f["/bathymetry"] else None

    _prog(0.1)

    n_pings, n_beams = beam_slant.shape
    if n_pings == 0:
        raise ValueError("No pings found in HDF5 file")

    # Interpolate nav to each ping timestamp
    lat_pp = np.interp(ping_ts, nav_ts, nav_lat)
    lon_pp = np.interp(ping_ts, nav_ts, nav_lon)
    hdg_pp = np.interp(ping_ts, nav_ts, nav_hdg)
    rol_pp = np.interp(ping_ts, nav_ts, nav_rol)
    pit_pp = np.interp(ping_ts, nav_ts, nav_pit)

    _prog(0.2)

    # Earth radius factors (metres per degree at mean latitude)
    mean_lat = float(np.nanmean(lat_pp))
    M_PER_DEG_LAT = 111320.0
    M_PER_DEG_LON = 111320.0 * np.cos(np.radians(mean_lat))

    # Accumulation: collect all valid (lat, lon, depth) triples
    all_lat   = []
    all_lon   = []
    all_depth = []

    max_angle_rad = np.radians(max_angle_deg)

    for i in range(n_pings):
        if i % 500 == 0:
            _prog(0.2 + 0.5 * i / n_pings)

        lat0 = lat_pp[i]
        lon0 = lon_pp[i]
        hdg  = hdg_pp[i]
        rol  = rol_pp[i]
        pit  = pit_pp[i]

        if lat0 == 0.0 and lon0 == 0.0:
            continue

        hdg_rad = np.radians(hdg)
        rol_rad = np.radians(rol)
        pit_rad = np.radians(pit)

        # beam_angles is stored in RADIANS by bth0_parser (beam_angle_rad[])
        # beam_slant is slant range in metres
        angle_rad = beam_angles[i]    # already radians — do NOT call np.radians()
        slant     = beam_slant[i]

        # Filter: valid slant range, within max_angle, and quality flag set
        # beam_quality nibble: bit3=phase_detect, bit2=magnitude_detect
        # discard beams where neither phase nor magnitude was detected (quality==0)
        valid = (
            np.isfinite(slant) & (slant > 0.0) &
            np.isfinite(angle_rad) &
            (np.abs(angle_rad) <= max_angle_rad)
        )
        if beam_qual is not None:
            q = beam_qual[i]
            n_valid_beams = n_pts_arr[i] if n_pts_arr is not None else beam_slant.shape[1]
            quality_mask = np.zeros(len(valid), dtype=bool)
            quality_mask[:int(n_valid_beams)] = (q[:int(n_valid_beams)] & 0x0C) != 0
            valid = valid & quality_mask
        if not np.any(valid):
            continue

        a = angle_rad[valid]   # radians, port < 0, starboard > 0
        r = slant[valid]       # slant range in metres

        # R2Sonic has Roll Stabilize + Pitch Stabilize active:
        # beam_angle_rad is already in the stabilised world frame (angle from
        # true vertical). No additional roll/pitch correction needed here.
        y = r * np.sin(a)   # across-track offset, starboard positive (metres)
        z = r * np.cos(a)   # vertical depth, down positive (metres)

        # Rotate across-track to geographic N/E using heading.
        # Heading: 0=N, 90=E, CW positive.
        # Starboard unit vector: N=-sin(hdg), E=+cos(hdg)
        north_offset_m = -y * np.sin(hdg_rad)
        east_offset_m  =  y * np.cos(hdg_rad)

        depth = z

        beam_lat = lat0 + north_offset_m / M_PER_DEG_LAT
        beam_lon = lon0 + east_offset_m  / M_PER_DEG_LON

        all_lat.append(beam_lat)
        all_lon.append(beam_lon)
        all_depth.append(depth)

    _prog(0.7)

    if not all_lat:
        raise ValueError("No valid beams after filtering")

    all_lat   = np.concatenate(all_lat)
    all_lon   = np.concatenate(all_lon)
    all_depth = np.concatenate(all_depth)

    result = grid_points(all_lat, all_lon, all_depth, n_pings,
                         mean_lat=float(np.nanmean(lat_pp)),
                         resolution_m=resolution_m, fill_gaps=fill_gaps,
                         progress_cb=lambda f: _prog(0.75 + 0.25 * f))
    _prog(1.0)
    return result


# ── GeoTIFF export ─────────────────────────────────────────────────────────────

def export_geotiff(grid: BathyGrid, out_path: str) -> None:
    """Export BathyGrid as a single-band GeoTIFF (EPSG:4326, depth positive down)."""
    try:
        import rasterio
        from rasterio.transform import from_bounds
        from rasterio.crs import CRS
    except ImportError:
        raise ImportError("rasterio not installed — pip install rasterio")

    data = np.flipud(grid.depth_grid)   # rasterio row 0 = north
    nrows, ncols = data.shape
    transform = from_bounds(
        grid.lon_min, grid.lat_min,
        grid.lon_max, grid.lat_max,
        ncols, nrows
    )
    with rasterio.open(
        out_path, 'w',
        driver='GTiff',
        height=nrows, width=ncols,
        count=1,
        dtype='float32',
        crs=CRS.from_epsg(4326),
        transform=transform,
        nodata=float('nan'),
        compress='deflate',
    ) as dst:
        dst.write(data.astype(np.float32), 1)


# ── XYZ export ────────────────────────────────────────────────────────────────

def export_xyz(grid: BathyGrid, out_path: str) -> None:
    """Export BathyGrid as ASCII XYZ point cloud (lon lat depth)."""
    valid = np.isfinite(grid.depth_grid)
    lons  = grid.lon_grid[valid]
    lats  = grid.lat_grid[valid]
    deps  = grid.depth_grid[valid]
    data  = np.column_stack([lons, lats, deps])
    np.savetxt(out_path, data, fmt='%.8f %.8f %.4f', header='lon lat depth_m')
