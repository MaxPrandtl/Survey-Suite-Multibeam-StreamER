"""
raw_processor.py
Processes bathymetry from a surveydriver .raw file (BTH0 + STDBIN nav).

Two-pass approach:
  Pass 1: collect all STDBIN frames (port 1886) → nav arrays
  Pass 2: stream BTH0 frames (port 4000), georeference each ping on-the-fly,
          collect (lat, lon, depth) points → grid via grid_points()

Format references:
  BTH0 parser: surveydriver/src/bth0_parser.cpp
  STDBIN V3 parser: surveydriver/src/stdbin_parser.cpp
"""

import os
import struct

import numpy as np

from .hdf5_processor import BathyGrid, grid_points

# ── Raw record header ─────────────────────────────────────────────────────────
_REC = struct.Struct('<dHH')   # rx_time(f64), port(u16), payload_len(u16)
_REC_SIZE = _REC.size          # 12

# ── STDBIN V3 block sizes (from stdbin_parser.cpp NAV_SIZES[]) ────────────────
_NAV_SIZES = (
    12, 12, 16,  8, 12, 12, 12, 21, 16, 12,
    12,  8,  8,  4,  8, 16, 12,  4,  4, 12,
     4, 12, 12, 12,  8, 12, 16, 12, 12, 12, 12,
)
_EXT_NAV_SIZES  = (12, 12, 12, 12, 12, 21, 16)
_EXT_DATA_SIZES = (
     5, 46, 46, 46, 13, 13, 49, 49, 49, 12,
    37, 33,  8,  8, 41, 41, 41, 41,  9,  9,
     9, 37, 33,  0, 16, 17, 17, 12,
)

# ── BTH0 section names (u16 big-endian) ───────────────────────────────────────
_SEC_H0 = 0x4830   # 'H0'
_SEC_R0 = 0x5230   # 'R0'
_SEC_A0 = 0x4130   # 'A0'
_SEC_A2 = 0x4132   # 'A2'
_SEC_Q0 = 0x5130   # 'Q0'

_BTH0_MAGIC = b'BTH0'
# H0 field offsets from h0d (payload[16:])
_H0_TIME_SEC   = 24   # u32 BE
_H0_TIME_NS    = 28   # u32 BE
_H0_SV         = 40   # f32 BE   sound speed m/s
_H0_N_PTS      = 110  # u16 BE


# ── STDBIN V3 single-frame parser ─────────────────────────────────────────────

def _parse_stdbin(payload: bytes):
    """
    Parse a STDBIN V3 packet.  Returns (heading_deg, roll_deg, pitch_deg,
    lat_deg, lon_deg) or None on failure.
    Only extracts AttitudeHeading (bit 0) and Position (bit 7).
    """
    if len(payload) < 29:
        return None
    if payload[0] != 73 or payload[1] != 88 or payload[2] != 3:  # 'I','X',3
        return None

    nav_mask      = struct.unpack_from('>I', payload, 3)[0]
    ext_nav_mask  = struct.unpack_from('>I', payload, 7)[0]
    ext_data_mask = struct.unpack_from('>I', payload, 11)[0]
    tsize         = struct.unpack_from('>H', payload, 15)[0]

    if len(payload) < tsize or tsize < 29:
        return None

    off = 25
    end = tsize - 4  # exclude 4-byte checksum at end

    heading = roll = pitch = lat = lon = 0.0
    has_att = has_pos = False

    for bit in range(31):
        if not (nav_mask & (1 << bit)):
            continue
        sz = _NAV_SIZES[bit]
        if off + sz > end:
            break
        if bit == 0:   # AttitudeHeading: heading(f32), roll(f32), pitch(f32)
            heading = struct.unpack_from('>f', payload, off)[0]
            roll    = struct.unpack_from('>f', payload, off + 4)[0]
            pitch   = struct.unpack_from('>f', payload, off + 8)[0]
            has_att = True
        elif bit == 7:  # Position: lat(f64), lon(f64), alt_ref(u8), alt(f32)
            lat = struct.unpack_from('>d', payload, off)[0]
            lon = struct.unpack_from('>d', payload, off + 8)[0]
            has_pos = True
        off += sz

    if not (has_att and has_pos):
        return None
    return heading, roll, pitch, lat, lon


# ── BTH0 single-ping parser ───────────────────────────────────────────────────

def _parse_bth0(payload: bytes):
    """
    Parse a BTH0 UDP payload.
    Returns (ping_time_s, sv_ms, n_pts, depths_m[n], angles_rad[n], quality[n])
    or None on failure.
    """
    if len(payload) < 12 + 116:
        return None
    if payload[:4] != _BTH0_MAGIC:
        return None

    # H0 section starts at offset 12
    h0_name = struct.unpack_from('>H', payload, 12)[0]
    if h0_name != _SEC_H0:
        return None
    h0_size = struct.unpack_from('>H', payload, 14)[0]   # total incl. 4B hdr
    if h0_size < 116 or 12 + h0_size > len(payload):
        return None

    h0d = 16   # H0 data offset in payload (12 + 4)

    time_sec  = struct.unpack_from('>I', payload, h0d + _H0_TIME_SEC)[0]
    time_ns   = struct.unpack_from('>I', payload, h0d + _H0_TIME_NS)[0]
    ping_time = time_sec + time_ns * 1e-9
    sv        = struct.unpack_from('>f', payload, h0d + _H0_SV)[0]
    n_pts     = struct.unpack_from('>H', payload, h0d + _H0_N_PTS)[0]

    if n_pts == 0 or n_pts > 1024:
        return None

    # Parse remaining sections
    pos    = 12 + h0_size
    r0_sf  = None
    r0_raw = None
    angles = None
    quality = np.full(n_pts, 0x0C, dtype=np.uint8)  # default: valid

    while pos + 4 <= len(payload):
        sec_name = struct.unpack_from('>H', payload, pos)[0]
        sec_size = struct.unpack_from('>H', payload, pos + 2)[0]
        if sec_size < 4 or pos + sec_size > len(payload):
            break
        sd = pos + 4  # section data start

        if sec_name == _SEC_R0:
            # ScalingFactor(f32) + Range[N](u16 BE)
            r0_sf = struct.unpack_from('>f', payload, sd)[0]
            raw_bytes = payload[sd + 4: sd + 4 + n_pts * 2]
            if len(raw_bytes) >= n_pts * 2:
                r0_raw = np.frombuffer(raw_bytes, dtype='>u2').astype(np.float32)

        elif sec_name == _SEC_A0:
            # AngleFirst(f32) + AngleLast(f32) — linear spacing
            first = struct.unpack_from('>f', payload, sd)[0]
            last  = struct.unpack_from('>f', payload, sd + 4)[0]
            angles = np.linspace(first, last, n_pts, dtype=np.float32)

        elif sec_name == _SEC_A2:
            # AngleFirst(f32) + SF(f32) + MoreInfo[6×4B] + AngleStep[N](u16 BE)
            first  = struct.unpack_from('>f', payload, sd)[0]
            sf_a2  = struct.unpack_from('>f', payload, sd + 4)[0]
            sp     = sd + 32   # skip AngleFirst + SF + 6×MoreInfo
            step_bytes = payload[sp: sp + n_pts * 2]
            if len(step_bytes) >= n_pts * 2:
                steps  = np.frombuffer(step_bytes, dtype='>u2').astype(np.uint32)
                cumsum = np.cumsum(steps)
                angles = (first + cumsum.astype(np.float32) * sf_a2)

        elif sec_name == _SEC_Q0:
            # 4-bit quality, 8 beams per u32, packed left-to-right
            # bits: 3=phase_detect, 2=magnitude_detect
            n_words = (n_pts + 7) // 8
            q_bytes = payload[sd: sd + n_words * 4]
            if len(q_bytes) >= n_words * 4:
                words  = np.frombuffer(q_bytes, dtype='>u4').astype(np.uint32)
                shifts = np.array([28, 24, 20, 16, 12, 8, 4, 0], dtype=np.uint32)
                nibbles = ((words[:, None] >> shifts[None, :]) & 0xF)
                quality = nibbles.reshape(-1)[:n_pts].astype(np.uint8)

        pos += sec_size

    if r0_sf is None or r0_raw is None or angles is None:
        return None

    # Convert two-way travel time to slant range metres
    depths = r0_raw * r0_sf * sv * 0.5

    return ping_time, sv, n_pts, depths, angles, quality


# ── Main entry point ──────────────────────────────────────────────────────────

def process_raw(raw_path: str,
                resolution_m: float = 0.1,
                max_angle_deg: float = 65.0,
                fill_gaps: bool = False,
                progress_cb=None) -> BathyGrid:
    """
    Process bathymetry from a .raw file produced by surveydriver.

    Requires STDBIN (port 1886) and BTH0 (port 4000) both present.
    Use raw_inspector.py to verify before calling this function.

    Parameters
    ----------
    raw_path      : path to .raw file
    resolution_m  : grid cell size in metres
    max_angle_deg : discard beams beyond this nadir angle
    fill_gaps     : interpolate empty grid cells with scipy
    progress_cb   : optional callable(fraction 0-1)
    """
    def _prog(f):
        if progress_cb: progress_cb(float(f))

    file_size = os.path.getsize(raw_path)
    _prog(0.0)

    # ── Pass 1: collect STDBIN nav ────────────────────────────────────────────
    nav_ts_l, nav_lat_l, nav_lon_l = [], [], []
    nav_hdg_l, nav_rol_l, nav_pit_l = [], [], []

    with open(raw_path, 'rb') as f:
        bytes_read = 0
        while True:
            hdr = f.read(_REC_SIZE)
            if len(hdr) < _REC_SIZE:
                break
            rx_time, port, plen = _REC.unpack(hdr)
            payload = f.read(plen)
            if len(payload) < plen:
                break
            bytes_read += _REC_SIZE + plen

            if port == 1886:
                r = _parse_stdbin(payload)
                if r:
                    hdg, rol, pit, lat, lon = r
                    nav_ts_l.append(rx_time)
                    nav_lat_l.append(lat); nav_lon_l.append(lon)
                    nav_hdg_l.append(hdg); nav_rol_l.append(rol)
                    nav_pit_l.append(pit)

            _prog(0.3 * bytes_read / max(1, file_size))

    if not nav_ts_l:
        raise ValueError(
            "Nessun frame STDBIN trovato nel raw file (porta 1886).\n"
            "Usa 'Importa nav da HDF5' per aggiungere i dati di navigazione."
        )

    nav_ts  = np.array(nav_ts_l,  dtype=np.float64)
    nav_lat = np.array(nav_lat_l, dtype=np.float64)
    nav_lon = np.array(nav_lon_l, dtype=np.float64)
    nav_hdg = np.array(nav_hdg_l, dtype=np.float32)
    nav_rol = np.array(nav_rol_l, dtype=np.float32)
    nav_pit = np.array(nav_pit_l, dtype=np.float32)

    mean_lat = float(np.nanmean(nav_lat))
    M_PER_DEG_LAT = 111320.0
    M_PER_DEG_LON = 111320.0 * np.cos(np.radians(mean_lat))
    max_angle_rad = np.radians(max_angle_deg)

    _prog(0.3)

    # ── Pass 2: stream BTH0 pings, georeference on-the-fly ───────────────────
    all_lat_l, all_lon_l, all_depth_l = [], [], []
    n_pings = 0

    with open(raw_path, 'rb') as f:
        bytes_read = 0
        while True:
            hdr = f.read(_REC_SIZE)
            if len(hdr) < _REC_SIZE:
                break
            rx_time, port, plen = _REC.unpack(hdr)
            payload = f.read(plen)
            if len(payload) < plen:
                break
            bytes_read += _REC_SIZE + plen

            if port != 4000:
                continue

            r = _parse_bth0(payload)
            if not r:
                continue

            ping_time, sv, n_pts, depths, angles, quality = r

            # Interpolate nav at this ping time (use rx_time as fallback if
            # BTH0 sonar clock is 1970-01-01 due to missing PPS)
            t_interp = rx_time if ping_time < 1e8 else ping_time
            lat0 = float(np.interp(t_interp, nav_ts, nav_lat))
            lon0 = float(np.interp(t_interp, nav_ts, nav_lon))
            hdg  = float(np.interp(t_interp, nav_ts, nav_hdg))

            if lat0 == 0.0 and lon0 == 0.0:
                continue

            # Quality + angle filter
            valid = (
                np.isfinite(depths) & (depths > 0.0) &
                np.isfinite(angles) &
                (np.abs(angles) <= max_angle_rad) &
                ((quality & 0x0C) != 0)   # at least phase or magnitude detection
            )
            if not np.any(valid):
                continue

            a = angles[valid]   # radians, port<0, starboard>0
            d = depths[valid]   # slant range metres

            # R2Sonic Roll+Pitch stabilise ON → angles already in world frame.
            # Decompose slant range into across-track (y) and vertical (z).
            y = d * np.sin(a)   # across-track, starboard positive, metres
            z = d * np.cos(a)   # vertical, down positive, metres

            # Rotate across-track to geographic frame using heading (°, CW from N)
            hdg_rad = np.radians(hdg)
            north_m = -y * np.sin(hdg_rad)
            east_m  =  y * np.cos(hdg_rad)

            beam_lat = lat0 + north_m / M_PER_DEG_LAT
            beam_lon = lon0 + east_m  / M_PER_DEG_LON

            all_lat_l.append(beam_lat.astype(np.float64))
            all_lon_l.append(beam_lon.astype(np.float64))
            all_depth_l.append(z.astype(np.float32))
            n_pings += 1

            if n_pings % 200 == 0:
                _prog(0.3 + 0.55 * bytes_read / max(1, file_size))

    if not all_lat_l:
        raise ValueError("Nessun beam valido dopo il filtraggio")

    _prog(0.85)

    all_lat   = np.concatenate(all_lat_l)
    all_lon   = np.concatenate(all_lon_l)
    all_depth = np.concatenate(all_depth_l)

    return grid_points(
        all_lat, all_lon, all_depth, n_pings,
        mean_lat=mean_lat,
        resolution_m=resolution_m,
        fill_gaps=fill_gaps,
        progress_cb=lambda f: _prog(0.85 + 0.15 * f),
    )
