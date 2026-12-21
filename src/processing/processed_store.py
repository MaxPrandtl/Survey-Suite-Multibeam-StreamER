"""
processed_store.py — on-disk store of georeferenced soundings (the analysis "project").

A processing run streams the georeferenced soundings to a chunked, resizable HDF5 file
so the full point cloud is never held in RAM. The grid / point-cloud / export stages read
it back in chunks (or a decimated subset). This mirrors how Qimera keeps processed data in
a project on disk instead of in volatile memory.

Layout:
    <name>.proc.h5
      /soundings/lat      float64  (WGS84 degrees, full precision)
      /soundings/lon      float64
      /soundings/depth    float32  (metres, datum given in attrs)
      /soundings/ping_id  uint32
      attrs on /soundings: n_points, lat_min/max, lon_min/max, depth_min/max, datum
    <name>.json           sidecar with config + source files (reproducibility)
"""

import os
import json
import datetime
import numpy as np

try:
    import h5py
    _HAS_H5PY = True
except ImportError:
    _HAS_H5PY = False

_CHUNK = 1_000_000


def sidecar_path(proc_path: str) -> str:
    """mission.proc.h5 → mission.proc.json ; mission.h5 → mission.json"""
    return os.path.splitext(proc_path)[0] + ".json"


class ProcessedWriter:
    """Append-only writer for the soundings store (chunked, resizable)."""

    def __init__(self, path: str, chunk: int = _CHUNK):
        if not _HAS_H5PY:
            raise RuntimeError("h5py non disponibile")
        self.path = path
        self._f = h5py.File(path, "w")
        g = self._f.create_group("soundings")
        mk = lambda name, dt: g.create_dataset(
            name, shape=(0,), maxshape=(None,), dtype=dt, chunks=(chunk,))
        self._lat = mk("lat", "f8")
        self._lon = mk("lon", "f8")
        self._dep = mk("depth", "f4")
        self._pid = mk("ping_id", "u4")
        # Per-sounding beam angle (radians, signed, sensor frame). Enables
        # angle-based weighting at grid time (outer beams down-weighted). f4 is
        # ample precision for an angle. Filled with NaN when a caller omits it.
        self._ang = mk("beam_angle", "f4")
        self._has_angle = False
        self._n = 0
        self._lat_min = self._lon_min = np.inf
        self._lat_max = self._lon_max = -np.inf
        self._d_min = np.inf
        self._d_max = -np.inf

    def append(self, lat, lon, depth, pid, angle=None):
        k = int(lat.shape[0])
        if k == 0:
            return
        new = self._n + k
        self._lat.resize((new,)); self._lat[self._n:new] = lat
        self._lon.resize((new,)); self._lon[self._n:new] = lon
        self._dep.resize((new,)); self._dep[self._n:new] = depth
        self._pid.resize((new,)); self._pid[self._n:new] = pid
        self._ang.resize((new,))
        if angle is None:
            self._ang[self._n:new] = np.nan
        else:
            self._ang[self._n:new] = angle
            self._has_angle = True
        self._n = new
        self._lat_min = min(self._lat_min, float(lat.min()))
        self._lat_max = max(self._lat_max, float(lat.max()))
        self._lon_min = min(self._lon_min, float(lon.min()))
        self._lon_max = max(self._lon_max, float(lon.max()))
        df = depth[np.isfinite(depth)]
        if df.size:
            self._d_min = min(self._d_min, float(df.min()))
            self._d_max = max(self._d_max, float(df.max()))

    @property
    def n_points(self) -> int:
        return self._n

    def write_trajectory(self, trajectory):
        """Store a (decimated) drone trajectory inside the project so it can be
        reopened self-contained — the 3D views draw the track without the source
        HDF5. `trajectory` is a dict of 1-D arrays; only present channels are saved
        (timestamps, lat, lon, altitude, depth)."""
        if not trajectory:
            return
        g = self._f.require_group("trajectory")
        _dt = {"timestamps": "f8", "lat": "f8", "lon": "f8",
               "altitude": "f4", "depth": "f4"}
        for key, dt in _dt.items():
            arr = trajectory.get(key)
            if arr is None:
                continue
            arr = np.asarray(arr)
            if arr.size == 0:
                continue
            if key in g:
                del g[key]
            g.create_dataset(key, data=arr.astype(dt))

    def finalize(self, datum="MSL", config=None, source_files=None, trajectory=None):
        a = self._f["soundings"].attrs
        a["n_points"] = self._n
        a["lat_min"] = self._lat_min; a["lat_max"] = self._lat_max
        a["lon_min"] = self._lon_min; a["lon_max"] = self._lon_max
        a["depth_min"] = self._d_min if np.isfinite(self._d_min) else 0.0
        a["depth_max"] = self._d_max if np.isfinite(self._d_max) else 0.0
        a["datum"] = datum
        a["has_angle"] = bool(self._has_angle)
        try:
            a["config_json"] = json.dumps(config or {}, ensure_ascii=False)
            a["source_files_json"] = json.dumps(list(source_files or []), ensure_ascii=False)
            a["created"] = datetime.datetime.now().isoformat(timespec="seconds")
        except Exception:
            pass
        if trajectory:
            try:
                self.write_trajectory(trajectory)
            except Exception:
                pass
        self._f.close()
        meta = {
            "created": datetime.datetime.now().isoformat(timespec="seconds"),
            "n_points": int(self._n),
            "datum": datum,
            "bbox": {"lat_min": self._lat_min, "lat_max": self._lat_max,
                     "lon_min": self._lon_min, "lon_max": self._lon_max},
            "config": config or {},
            "source_files": list(source_files or []),
        }
        try:
            with open(sidecar_path(self.path), "w", encoding="utf-8") as fh:
                json.dump(meta, fh, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def abort(self):
        try:
            self._f.close()
        except Exception:
            pass


class ProcessedReader:
    """Chunked reader for the soundings store."""

    def __init__(self, path: str):
        if not _HAS_H5PY:
            raise RuntimeError("h5py non disponibile")
        self.path = path
        self._f = h5py.File(path, "r")
        self._g = self._f["soundings"]
        a = self._g.attrs
        self.n_points = int(a.get("n_points", self._g["lat"].shape[0]))
        self.datum = str(a.get("datum", "MSL"))
        self.lat_min = float(a.get("lat_min", 0.0)); self.lat_max = float(a.get("lat_max", 0.0))
        self.lon_min = float(a.get("lon_min", 0.0)); self.lon_max = float(a.get("lon_max", 0.0))
        self.depth_min = float(a.get("depth_min", 0.0)); self.depth_max = float(a.get("depth_max", 0.0))
        self.created = str(a.get("created", ""))
        # Config + source files: prefer the in-file attrs, fall back to the sidecar.
        self.config = {}
        self.source_files = []
        try:
            self.config = json.loads(a["config_json"]) if "config_json" in a else {}
            self.source_files = (json.loads(a["source_files_json"])
                                 if "source_files_json" in a else [])
        except Exception:
            pass
        if not self.config or not self.source_files:
            try:
                with open(sidecar_path(path), "r", encoding="utf-8") as fh:
                    meta = json.load(fh)
                self.config = self.config or meta.get("config", {})
                self.source_files = self.source_files or meta.get("source_files", [])
            except Exception:
                pass
        self.has_trajectory = "trajectory" in self._f
        self.has_angle = bool(a.get("has_angle", False)) and ("beam_angle" in self._g)

    def read_trajectory(self):
        """Return the stored trajectory as a dict of arrays, or None if absent."""
        if "trajectory" not in self._f:
            return None
        g = self._f["trajectory"]
        out = {}
        for key in ("timestamps", "lat", "lon", "altitude", "depth"):
            if key in g:
                out[key] = g[key][:]
        return out or None

    def iter_chunks(self, size: int = _CHUNK, with_angle: bool = False):
        """Yield blocks of up to `size` soundings. By default (lat, lon, depth);
        with with_angle=True, (lat, lon, depth, beam_angle) — angle is NaN-filled
        when the project has none, so callers can rely on the 4-tuple shape."""
        lat = self._g["lat"]; lon = self._g["lon"]; dep = self._g["depth"]
        ang = self._g["beam_angle"] if (with_angle and "beam_angle" in self._g) else None
        n = self.n_points
        for i in range(0, n, size):
            j = min(i + size, n)
            if with_angle:
                a = (ang[i:j] if ang is not None
                     else np.full(j - i, np.nan, dtype=np.float32))
                yield lat[i:j], lon[i:j], dep[i:j], a
            else:
                yield lat[i:j], lon[i:j], dep[i:j]

    def read_decimated(self, max_points: int):
        """Return (lat, lon, depth) subsampled with a uniform stride to <= max_points."""
        n = self.n_points
        if n == 0:
            e = np.array([], dtype=np.float64)
            return e, e, e.astype(np.float32)
        step = max(1, n // max_points) if max_points and max_points > 0 else 1
        lat = self._g["lat"][::step]
        lon = self._g["lon"][::step]
        dep = self._g["depth"][::step]
        return lat, lon, dep

    def close(self):
        try:
            self._f.close()
        except Exception:
            pass
