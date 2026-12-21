"""
Settings Manager for SINAPS Map Viewer
Handles configuration persistence with JSON, defaults, and validation
"""

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional
from datetime import datetime


class SettingsManager:
    """
    Manages application settings with JSON persistence.
    Provides default values, validation, and easy access.
    """

    # ============================================================================
    # DEFAULT SETTINGS - Modifica questi valori per cambiare i defaults
    # ============================================================================
    DEFAULT_SETTINGS = {
        # Database Configuration
        "database": {
            "db_path": "",  # Path to .db file
            "last_used_dbs": []  # History of recent databases (max 5)
        },

        # CSV Export Configuration
        "csv_export": {
            "vessel_csv": "vessel_gnss.csv",
            "drone_csv": "drone_usbl.csv",
            "manual_pins_csv": "manual_pins.csv",
            "export_directory": ".",  # Directory where CSVs are saved
            "auto_export": True,  # Auto-export when data changes
        },

        # Map Display Configuration
        "map_display": {
            "max_points_vessel": 50,
            "max_points_drone": 50,
            "zoom_factor": 1.0,
            "show_vessel": True,
            "show_drone": True,
            "show_manual_pins": True,
            "show_reference_point": False,
            "reference_point": {
                "lat": 0.0,
                "lon": 0.0,
                "name": "Reference Point"
            }
        },

        # Update/Refresh Configuration
        "update": {
            "auto_refresh_enabled": True,
            "refresh_interval_seconds": 1.0,  # Float to support sub-second intervals (min: 0.1)
            "browser_auto_refresh": True,
            "browser_refresh_interval_seconds": 15
        },

        # Playback Configuration
        "playback": {
            "mode": "live",  # "live" or "replay" - LIVE is default for real-time monitoring
            "replay_speed": 5.0,  # Speed multiplier for replay (1.0 = real-time)
            "loop_replay": False,  # Loop replay when finished
            "replay_start_time": None,  # Custom start time for replay (None = use DB min)
            "replay_end_time": None,  # Custom end time for replay (None = use DB max)
        },

        # Manual Pins Configuration
        "manual_pins": {
            "pins_directory": "pins",  # Directory for pin JSON files (relative to app root)
            "current_file": "",  # Currently active pin file
            "default_color": "red",
            "default_icon": "map-marker",
            "default_label_visible": False,
            "auto_save": True,
            "show_on_map": True,  # Show pins on map by default
            "available_colors": ["red", "blue", "green", "yellow", "orange", "purple"],
            "available_icons": ["map-marker", "anchor", "flag", "ship", "life-ring", "exclamation-triangle", "star"]
        },

        # GUI Configuration
        "gui": {
            "window_width": 1400,
            "window_height": 900,
            "settings_panel_width": 350,
            "theme": "default",  # Future: light/dark theme
            "language": "it"  # Future: internationalization
        },

        # Mission recording
        "missions": {
            "folder": "C:/Missions",
            "active_project": "",   # name of the last activated project
        },

        # STDBIN / surveydriver
        "stdbin": {
            "ipc_port": 9876,
            "phins_ip": "192.168.36.235",
            "phins_port": 1886,
        },

        # Trail appearance options
        "trail": {
            "drone_color": "#cc0000",
            "drone_line_weight": 2,
            "drone_point_radius": 3,
            "drone_opacity": 0.8,
            "drone_marker_color": "#cc0000",
            "vessel_color": "#0066cc",
            "vessel_line_weight": 2,
            "vessel_opacity": 0.7,
            "vessel_marker_color": "#0066cc",
        },

        # Advanced Settings
        "advanced": {
            "enable_debug_mode": False,
            "log_file": "sinaps_viewer.log",
            "cache_enabled": True,
            "max_history_entries": 1000
        }
    }

    def __init__(self, config_file: str = "config.json"):
        """
        Initialize settings manager.

        Args:
            config_file: Path to JSON configuration file
        """
        self.config_file = Path(config_file)
        self.settings: Dict[str, Any] = {}
        self._load_settings()

    def _load_settings(self) -> None:
        """Load settings from JSON file or create with defaults."""
        if self.config_file.exists():
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    loaded_settings = json.load(f)
                    # Merge with defaults (in case new settings were added)
                    self.settings = self._merge_settings(self.DEFAULT_SETTINGS.copy(), loaded_settings)
                    print(f"[OK] Settings loaded from: {self.config_file}")
            except json.JSONDecodeError as e:
                print(f"[WARNING]  Error reading config file: {e}")
                print("   Using default settings")
                self.settings = self.DEFAULT_SETTINGS.copy()
                self._create_backup()
            except Exception as e:
                print(f"[WARNING]  Unexpected error loading settings: {e}")
                self.settings = self.DEFAULT_SETTINGS.copy()
        else:
            print(f"[INFO]  Config file not found, creating with defaults: {self.config_file}")
            self.settings = self.DEFAULT_SETTINGS.copy()
            self.save_settings()

    def _merge_settings(self, defaults: Dict, loaded: Dict) -> Dict:
        """
        Recursively merge loaded settings with defaults.
        This ensures new default keys are present even in old config files.
        """
        result = defaults.copy()
        for key, value in loaded.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._merge_settings(result[key], value)
            else:
                result[key] = value
        return result

    def _create_backup(self) -> None:
        """Create backup of corrupted config file."""
        if self.config_file.exists():
            backup_name = f"{self.config_file.stem}_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            backup_path = self.config_file.parent / backup_name
            try:
                import shutil
                shutil.copy2(self.config_file, backup_path)
                print(f"   Backup created: {backup_path}")
            except Exception as e:
                print(f"   Could not create backup: {e}")

    def save_settings(self) -> bool:
        """
        Save current settings to JSON file.

        Returns:
            True if successful, False otherwise
        """
        try:
            # Create directory if it doesn't exist
            self.config_file.parent.mkdir(parents=True, exist_ok=True)

            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(self.settings, f, indent=4, ensure_ascii=False)

            print(f"[OK] Settings saved to: {self.config_file}")
            return True

        except Exception as e:
            print(f"[ERROR] Error saving settings: {e}")
            return False

    def reset_to_defaults(self) -> None:
        """Reset all settings to defaults."""
        self.settings = self.DEFAULT_SETTINGS.copy()
        print("[OK] Settings reset to defaults")

    def get(self, *keys: str, default: Any = None) -> Any:
        """
        Get setting value using dot notation.

        Args:
            *keys: Setting path (e.g., "database", "db_path")
            default: Default value if key not found

        Returns:
            Setting value or default

        Example:
            >>> settings.get("database", "db_path")
            >>> settings.get("map_display", "zoom_factor")
        """
        value = self.settings
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default
        return value

    def set(self, *keys: str, value: Any) -> None:
        """
        Set setting value using dot notation.

        Args:
            *keys: Setting path (e.g., "database", "db_path")
            value: Value to set

        Example:
            >>> settings.set("database", "db_path", value="C:/path/to/db.db")
            >>> settings.set("map_display", "zoom_factor", value=1.5)
        """
        current = self.settings
        for key in keys[:-1]:
            if key not in current:
                current[key] = {}
            current = current[key]
        current[keys[-1]] = value

    def get_section(self, section: str) -> Dict[str, Any]:
        """
        Get entire settings section.

        Args:
            section: Section name (e.g., "database", "map_display")

        Returns:
            Dictionary of section settings
        """
        return self.settings.get(section, {})

    def set_section(self, section: str, values: Dict[str, Any]) -> None:
        """
        Set entire settings section.

        Args:
            section: Section name
            values: Dictionary of values to set
        """
        if section in self.settings:
            self.settings[section].update(values)
        else:
            self.settings[section] = values

    def validate_database_path(self, path: str) -> bool:
        """
        Validate database file path.

        Args:
            path: Path to database file

        Returns:
            True if valid, False otherwise
        """
        if not path:
            return False

        db_path = Path(path)
        if not db_path.exists():
            print(f"[WARNING]  Database file not found: {path}")
            return False

        if not db_path.suffix.lower() == '.db':
            print(f"[WARNING]  File is not a .db file: {path}")
            return False

        # Try to open as SQLite database
        try:
            import sqlite3
            conn = sqlite3.connect(str(db_path))
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' LIMIT 1")
            conn.close()
            return True
        except Exception as e:
            print(f"[WARNING]  Not a valid SQLite database: {e}")
            return False

    def add_recent_database(self, db_path: str, max_recent: int = 5) -> None:
        """
        Add database to recent files list.

        Args:
            db_path: Path to database
            max_recent: Maximum number of recent files to keep
        """
        recent = self.get("database", "last_used_dbs", default=[])

        # Remove if already exists
        if db_path in recent:
            recent.remove(db_path)

        # Add to front
        recent.insert(0, db_path)

        # Keep only max_recent items
        recent = recent[:max_recent]

        self.set("database", "last_used_dbs", value=recent)

    def get_absolute_csv_path(self, csv_type: str) -> Path:
        """
        Get absolute path for CSV file.

        Args:
            csv_type: Type of CSV ("vessel", "drone", or "manual_pins")

        Returns:
            Absolute Path object
        """
        csv_map = {
            "vessel": "vessel_csv",
            "drone": "drone_csv",
            "manual_pins": "manual_pins_csv"
        }

        if csv_type not in csv_map:
            raise ValueError(f"Invalid CSV type: {csv_type}")

        export_dir = Path(self.get("csv_export", "export_directory", default="."))
        csv_filename = self.get("csv_export", csv_map[csv_type], default=f"{csv_type}.csv")

        return (export_dir / csv_filename).resolve()

    def get_pins_directory(self) -> Path:
        """
        Get absolute path to pins directory.

        Returns:
            Absolute Path to pins directory
        """
        pins_dir = self.get("manual_pins", "pins_directory", default="pins")
        pins_path = Path(pins_dir)

        # If relative path, make it relative to config file directory
        if not pins_path.is_absolute():
            # Get the app root directory (parent of config directory)
            if self.config_file.parent.name == "config":
                app_root = self.config_file.parent.parent
            else:
                app_root = self.config_file.parent
            pins_path = app_root / pins_dir

        # Create directory if it doesn't exist
        pins_path.mkdir(parents=True, exist_ok=True)

        return pins_path.resolve()

    def export_settings(self, export_path: str) -> bool:
        """
        Export current settings to a different file.

        Args:
            export_path: Path where to export settings

        Returns:
            True if successful
        """
        try:
            with open(export_path, 'w', encoding='utf-8') as f:
                json.dump(self.settings, f, indent=4, ensure_ascii=False)
            print(f"[OK] Settings exported to: {export_path}")
            return True
        except Exception as e:
            print(f"[ERROR] Error exporting settings: {e}")
            return False

    def import_settings(self, import_path: str) -> bool:
        """
        Import settings from a file.

        Args:
            import_path: Path to settings file to import

        Returns:
            True if successful
        """
        try:
            with open(import_path, 'r', encoding='utf-8') as f:
                imported = json.load(f)

            # Merge with defaults to ensure all keys exist
            self.settings = self._merge_settings(self.DEFAULT_SETTINGS.copy(), imported)
            print(f"[OK] Settings imported from: {import_path}")
            return True
        except Exception as e:
            print(f"[ERROR] Error importing settings: {e}")
            return False

    def print_current_settings(self) -> None:
        """Print current settings in a readable format."""
        print("\n" + "=" * 60)
        print("CURRENT SETTINGS")
        print("=" * 60)
        print(json.dumps(self.settings, indent=2, ensure_ascii=False))
        print("=" * 60 + "\n")


# ============================================================================
# USAGE EXAMPLES
# ============================================================================

if __name__ == "__main__":
    print("="*60)
    print("SETTINGS MANAGER - Demo & Testing")
    print("="*60)

    # Create settings manager
    settings = SettingsManager("config.json")

    # Example 1: Get settings
    print("\n1️⃣  Reading settings:")
    db_path = settings.get("database", "db_path")
    print(f"   Database path: {db_path}")

    zoom = settings.get("map_display", "zoom_factor")
    print(f"   Zoom factor: {zoom}")

    # Example 2: Set settings
    print("\n2️⃣  Modifying settings:")
    settings.set("database", "db_path", value="C:/path/to/your/sinaps-database.db")
    settings.set("map_display", "zoom_factor", value=1.5)
    settings.set("csv_export", "export_directory", value="./exports")
    print("   [OK] Settings modified")

    # Example 3: Add recent database
    print("\n3️⃣  Adding to recent databases:")
    settings.add_recent_database("C:/path/to/db1.db")
    settings.add_recent_database("C:/path/to/db2.db")
    recent = settings.get("database", "last_used_dbs")
    print(f"   Recent DBs: {recent}")

    # Example 4: Get CSV paths
    print("\n4️⃣  CSV file paths:")
    vessel_csv = settings.get_absolute_csv_path("vessel")
    drone_csv = settings.get_absolute_csv_path("drone")
    pins_csv = settings.get_absolute_csv_path("manual_pins")
    print(f"   Vessel CSV: {vessel_csv}")
    print(f"   Drone CSV:  {drone_csv}")
    print(f"   Pins CSV:   {pins_csv}")

    # Example 5: Get entire section
    print("\n5️⃣  Getting entire section:")
    map_settings = settings.get_section("map_display")
    print(f"   Map display settings: {json.dumps(map_settings, indent=2)}")

    # Example 6: Save settings
    print("\n6️⃣  Saving settings:")
    settings.save_settings()

    # Example 7: Validate database
    print("\n7️⃣  Validating database path:")
    test_db = "sinaps-20231002-115159.db"
    is_valid = settings.validate_database_path(test_db)
    print(f"   Database '{test_db}' valid: {is_valid}")

    # Example 8: Print all settings
    print("\n8️⃣  Complete settings:")
    settings.print_current_settings()

    print("\n" + "="*60)
    print("[OK] Demo completed!")
    print("="*60)
