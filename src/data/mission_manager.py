"""
Mission Manager — project and recording session lifecycle.

On-disk structure:

  <missions_root>/
  └── ProjectName/
      ├── project.json
      ├── rec_001_20261017_143022/
      │   ├── part_000.h5
      │   ├── part_000.raw
      │   ├── part_001.h5   (auto-split at max_size_mb)
      │   └── part_001.raw
      └── rec_002_20261017_162045/
          ├── part_000.h5
          └── part_000.raw

Pure Python — no Qt dependencies.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional


@dataclass
class DtmSession:
    """One DTM accumulation session — a folder containing grid.bin."""
    index: int
    folder: Path
    created_at: str   # YYYYMMDD_HHMMSS from folder name

    @property
    def grid_bin(self) -> Path:
        return self.folder / "grid.bin"

    @property
    def name(self) -> str:
        return self.folder.name

    @property
    def display_name(self) -> str:
        try:
            d = self.created_at        # YYYYMMDD_HHMMSS
            date = f"{d[0:4]}/{d[4:6]}/{d[6:8]}"
            time = f"{d[9:11]}:{d[11:13]}"
            return f"dtm_{self.index:03d}  {date}  {time}"
        except Exception:
            return self.name

    @property
    def has_data(self) -> bool:
        try:
            return self.grid_bin.exists() and self.grid_bin.stat().st_size > 48
        except Exception:
            return False


class LeverArms:
    def __init__(self, x_m: float = 0.0, y_m: float = 0.0, z_m: float = 0.0):
        self.x_m = x_m
        self.y_m = y_m
        self.z_m = z_m

    def to_dict(self) -> dict:
        return {"x_m": self.x_m, "y_m": self.y_m, "z_m": self.z_m}

    @classmethod
    def from_dict(cls, d: dict) -> "LeverArms":
        return cls(float(d.get("x_m", 0.0)), float(d.get("y_m", 0.0)), float(d.get("z_m", 0.0)))

    def __repr__(self) -> str:
        return f"LeverArms(x={self.x_m:.3f}, y={self.y_m:.3f}, z={self.z_m:.3f})"


class MissionProject:
    """Represents a loaded mission project."""

    def __init__(self, project_dir: Path, data: dict):
        self.project_dir = project_dir
        self._data = data

    # ── Properties ────────────────────────────────────────────────────────────

    @property
    def name(self) -> str:
        return self._data["project"]["name"]

    @property
    def operator(self) -> str:
        return self._data["project"].get("operator", "")

    @property
    def created(self) -> str:
        return self._data["project"].get("created", "")

    @property
    def lever_arms(self) -> LeverArms:
        return LeverArms.from_dict(self._data.get("lever_arms", {}))

    @property
    def max_size_mb(self) -> int:
        return int(self._data.get("recording", {}).get("max_size_mb", 1024))

    def set_max_size_mb(self, mb: int) -> None:
        """Set the auto-split size threshold (MB). Call save() to persist."""
        self._data.setdefault("recording", {})["max_size_mb"] = int(mb)

    @property
    def phins_ip(self) -> str:
        return self._data.get("vessel", {}).get("phins_ip", "192.168.36.235")

    @property
    def phins_stdbin_port(self) -> int:
        return int(self._data.get("vessel", {}).get("phins_stdbin_port", 1886))

    # ── Lever arms ─────────────────────────────────────────────────────────────

    def update_lever_arms(self, new_arms: LeverArms) -> None:
        """Record the change in changelog and update the current values."""
        old = self.lever_arms
        now = datetime.now().isoformat(timespec="seconds")
        self._data["lever_arms"].setdefault("changelog", []).append({
            "at": now,
            "old": old.to_dict(),
            "new": new_arms.to_dict(),
        })
        self._data["lever_arms"].update(new_arms.to_dict())
        self._data["lever_arms"]["updated_at"] = now

    # ── Recording directories ──────────────────────────────────────────────────

    def next_rec_index(self) -> int:
        existing = sorted(self.project_dir.glob("rec_???_*"))
        if not existing:
            return 1
        try:
            return int(existing[-1].name.split("_")[1]) + 1
        except (IndexError, ValueError):
            return len(existing) + 1

    def create_recording_dir(self) -> Path:
        idx = self.next_rec_index()
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        rec_dir = self.project_dir / f"rec_{idx:03d}_{ts}"
        rec_dir.mkdir(parents=True, exist_ok=True)
        return rec_dir

    def list_recordings(self) -> list:
        return sorted(self.project_dir.glob("rec_???_*"))

    def all_h5_files(self) -> list:
        return sorted(self.project_dir.glob("rec_*/*.h5"))

    # ── DTM sessions ──────────────────────────────────────────────────────────

    def list_dtm_sessions(self, rec_dir: Optional[Path] = None) -> List[DtmSession]:
        """List DTM sessions.

        rec_dir=None  → preview sessions in <project_dir>/dtm/
        rec_dir=Path  → recording sessions in <rec_dir>/dtm/
        """
        base = (rec_dir / "dtm") if rec_dir else (self.project_dir / "dtm")
        if not base.exists():
            return []
        sessions = []
        for d in sorted(base.glob("dtm_???_*")):
            if not d.is_dir():
                continue
            parts = d.name.split("_", 2)
            try:
                idx = int(parts[1])
                ts = parts[2] if len(parts) > 2 else ""
                sessions.append(DtmSession(idx, d, ts))
            except (IndexError, ValueError):
                pass
        return sessions

    def create_dtm_session(self, rec_dir: Optional[Path] = None) -> DtmSession:
        """Create a new numbered DTM session folder and return it."""
        base = (rec_dir / "dtm") if rec_dir else (self.project_dir / "dtm")
        base.mkdir(parents=True, exist_ok=True)
        existing = self.list_dtm_sessions(rec_dir)
        idx = (existing[-1].index + 1) if existing else 1
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        folder = base / f"dtm_{idx:03d}_{ts}"
        folder.mkdir(exist_ok=True)
        return DtmSession(idx, folder, ts)

    # ── Persistence ────────────────────────────────────────────────────────────

    def save(self) -> None:
        with open(self.project_dir / "project.json", "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2, ensure_ascii=False)

    def reload(self) -> None:
        with open(self.project_dir / "project.json", "r", encoding="utf-8") as f:
            self._data = json.load(f)


class MissionManager:
    """
    Creates and manages mission projects on disk.
    Pure Python — no Qt dependencies.
    """

    def __init__(self, missions_root: str):
        self.missions_root = Path(missions_root)
        self.missions_root.mkdir(parents=True, exist_ok=True)

        self._active_project: Optional[MissionProject] = None
        self._active_rec_dir: Optional[Path] = None
        self._current_part: int = 0

        print(f"[MissionManager] Root: {self.missions_root}")

    # ── Project creation / loading ─────────────────────────────────────────────

    def create_project(
        self,
        name: str,
        operator: str,
        lever_arms: LeverArms,
        max_size_mb: int = 1024,
    ) -> MissionProject:
        project_dir = self.missions_root / name
        project_dir.mkdir(parents=True, exist_ok=True)

        now = datetime.now().isoformat(timespec="seconds")
        data = {
            "project": {
                "name": name,
                "created": now,
                "operator": operator,
                "missions_folder": str(self.missions_root),
            },
            "vessel": {
                "name": "Blucy",
                "phins_ip": "192.168.36.235",
                "phins_stdbin_port": 1886,
            },
            "lever_arms": {
                "updated_at": now,
                **lever_arms.to_dict(),
                "changelog": [],
            },
            "recording": {
                "max_size_mb": max_size_mb,
                "split_mode": "auto",
            },
        }

        project = MissionProject(project_dir, data)
        project.save()
        print(f"[MissionManager] Created project '{name}' at {project_dir}")
        return project

    def load_project(self, project_dir: Path) -> MissionProject:
        with open(project_dir / "project.json", "r", encoding="utf-8") as f:
            data = json.load(f)
        return MissionProject(project_dir, data)

    def list_projects(self) -> list:
        return sorted(
            p for p in self.missions_root.iterdir()
            if p.is_dir() and (p / "project.json").exists()
        )

    # ── Active state ───────────────────────────────────────────────────────────

    def set_active_project(self, project: MissionProject) -> None:
        self._active_project = project

    @property
    def active_project(self) -> Optional[MissionProject]:
        return self._active_project

    # ── Recording lifecycle ────────────────────────────────────────────────────

    def start_recording(self) -> Path:
        """
        Create a new rec_NNN directory and return base path for part_000
        (caller appends .h5 / .raw).
        """
        if self._active_project is None:
            raise RuntimeError("No active project — call set_active_project() first")
        self._active_rec_dir = self._active_project.create_recording_dir()
        self._current_part = 0
        base = self._active_rec_dir / f"part_{self._current_part:03d}"
        print(f"[MissionManager] Recording: {base}")
        return base

    def next_part(self) -> Path:
        """Called on auto-split (size limit) or manual split."""
        if self._active_rec_dir is None:
            raise RuntimeError("No active recording")
        self._current_part += 1
        base = self._active_rec_dir / f"part_{self._current_part:03d}"
        print(f"[MissionManager] Split → {base}")
        return base

    def current_part_base(self) -> Optional[Path]:
        if self._active_rec_dir is None:
            return None
        return self._active_rec_dir / f"part_{self._current_part:03d}"

    @property
    def active_rec_dir(self) -> Optional[Path]:
        return self._active_rec_dir

    @property
    def is_recording(self) -> bool:
        return self._active_rec_dir is not None

    def stop_recording(self) -> None:
        self._active_rec_dir = None
        self._current_part = 0
        print("[MissionManager] Recording stopped")

    # ── Lever arms update across all HDF5 files ────────────────────────────────

    def update_lever_arms(self, new_arms: LeverArms) -> int:
        """
        Update lever arms in project.json and in metadata attrs of every
        .h5 file in the project.  Returns number of HDF5 files updated.
        Silently skips if h5py is not installed.
        """
        if self._active_project is None:
            raise RuntimeError("No active project")

        self._active_project.update_lever_arms(new_arms)
        self._active_project.save()

        updated = 0
        try:
            import h5py
            for h5_path in self._active_project.all_h5_files():
                try:
                    with h5py.File(h5_path, "a") as f:
                        meta = f.require_group("metadata")
                        meta.attrs["lever_arm_x_m"] = new_arms.x_m
                        meta.attrs["lever_arm_y_m"] = new_arms.y_m
                        meta.attrs["lever_arm_z_m"] = new_arms.z_m
                        meta.attrs["lever_arms_updated_at"] = (
                            datetime.now().isoformat(timespec="seconds")
                        )
                    updated += 1
                except Exception as e:
                    print(f"[MissionManager] HDF5 update failed for {h5_path.name}: {e}")
        except ImportError:
            print("[MissionManager] h5py not installed — HDF5 lever arm update skipped")

        print(f"[MissionManager] Lever arms updated: project.json + {updated} .h5 file(s)")
        return updated
