"""
Pins Manager for Manual Georeferenced Pins
Handles CRUD operations on JSON pin files
"""

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any


# Available pin colors (AwesomeMarkers name -> actual hex)
PIN_COLORS = {
    "red": "#D63E2A",
    "darkred": "#A23336",
    "lightred": "#FF8E7F",
    "orange": "#F69730",
    "beige": "#FFCB92",
    "green": "#72B026",
    "darkgreen": "#728224",
    "lightgreen": "#BBF970",
    "blue": "#38AADD",
    "lightblue": "#8ADAFF",
    "cadetblue": "#436978",
    "purple": "#D252B9",
    "darkpurple": "#5B396B",
    "white": "#FBFBFB",
    "gray": "#575757",
    "lightgray": "#A3A3A3",
    "black": "#303030",
}

# Available pin icons (display name -> FontAwesome icon)
PIN_ICONS = {
    "Marker": "map-marker",
    "Anchor": "anchor",
    "Flag": "flag",
    "Ship": "ship",
    "Buoy": "life-ring",
    "Warning": "exclamation-triangle",
    "Star": "star"
}

# Leaflet AwesomeMarkers color mapping (all valid AwesomeMarkers color names)
LEAFLET_COLORS = {
    "red": "red",
    "darkred": "darkred",
    "lightred": "lightred",
    "orange": "orange",
    "beige": "beige",
    "green": "green",
    "darkgreen": "darkgreen",
    "lightgreen": "lightgreen",
    "blue": "blue",
    "lightblue": "lightblue",
    "cadetblue": "cadetblue",
    "purple": "purple",
    "darkpurple": "darkpurple",
    "white": "white",
    "gray": "gray",
    "lightgray": "lightgray",
    "black": "black",
}


class PinsManager:
    """
    Manages manual georeferenced pins stored in JSON files.

    Each JSON file has the structure:
    {
        "name": "File display name",
        "created": "ISO timestamp",
        "modified": "ISO timestamp",
        "pins": [
            {
                "id": "uuid",
                "title": "Pin title",
                "timestamp": "ISO timestamp",
                "lat": float,
                "lon": float,
                "notes": "optional notes",
                "depth": float or null,
                "style": {
                    "color": "red",
                    "icon": "map-marker",
                    "labelVisible": true
                }
            }
        ]
    }
    """

    def __init__(self, pins_directory: Path):
        """
        Initialize PinsManager.

        Args:
            pins_directory: Path to directory containing pin JSON files
        """
        self.pins_directory = Path(pins_directory)
        self.pins_directory.mkdir(parents=True, exist_ok=True)
        self._current_file: Optional[str] = None
        self._cache: Dict[str, Dict] = {}
        print(f"[PinsManager] Initialized with directory: {self.pins_directory}")

    def list_pin_files(self) -> List[str]:
        """
        List all JSON pin files in the directory.

        Returns:
            List of filenames (without path)
        """
        files = []
        for f in self.pins_directory.glob("*.json"):
            files.append(f.name)
        files.sort()
        print(f"[PinsManager] Found {len(files)} pin files")
        return files

    def create_new_file(self, name: str) -> Optional[str]:
        """
        Create a new pin file with the given name.

        Args:
            name: Display name for the file (will be sanitized for filename)

        Returns:
            Filename if created successfully, None otherwise
        """
        # Sanitize filename
        safe_name = "".join(c for c in name if c.isalnum() or c in (' ', '-', '_')).strip()
        safe_name = safe_name.replace(' ', '_')

        if not safe_name:
            safe_name = f"pins_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        filename = f"{safe_name}.json"
        filepath = self.pins_directory / filename

        # Avoid overwriting
        counter = 1
        while filepath.exists():
            filename = f"{safe_name}_{counter}.json"
            filepath = self.pins_directory / filename
            counter += 1

        # Create file structure
        data = {
            "name": name,
            "created": datetime.now().isoformat(),
            "modified": datetime.now().isoformat(),
            "pins": []
        }

        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            print(f"[PinsManager] Created new file: {filename}")
            self._cache[filename] = data
            return filename
        except Exception as e:
            print(f"[PinsManager] Error creating file: {e}")
            return None

    def load_pins_file(self, filename: str) -> Optional[Dict]:
        """
        Load a pin file.

        Args:
            filename: Name of the file to load

        Returns:
            File data dict or None if error
        """
        # Check cache first
        if filename in self._cache:
            return self._cache[filename]

        filepath = self.pins_directory / filename

        if not filepath.exists():
            print(f"[PinsManager] File not found: {filename}")
            return None

        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self._cache[filename] = data
            self._current_file = filename
            print(f"[PinsManager] Loaded file: {filename} ({len(data.get('pins', []))} pins)")
            return data
        except Exception as e:
            print(f"[PinsManager] Error loading file: {e}")
            return None

    def save_pins_file(self, filename: str, data: Dict) -> bool:
        """
        Save a pin file.

        Args:
            filename: Name of the file to save
            data: File data dict

        Returns:
            True if saved successfully
        """
        filepath = self.pins_directory / filename

        # Update modified timestamp
        data["modified"] = datetime.now().isoformat()

        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            self._cache[filename] = data
            print(f"[PinsManager] Saved file: {filename}")
            return True
        except Exception as e:
            print(f"[PinsManager] Error saving file: {e}")
            return False

    def delete_file(self, filename: str) -> bool:
        """
        Delete a pin file.

        Args:
            filename: Name of the file to delete

        Returns:
            True if deleted successfully
        """
        filepath = self.pins_directory / filename

        try:
            filepath.unlink()
            if filename in self._cache:
                del self._cache[filename]
            print(f"[PinsManager] Deleted file: {filename}")
            return True
        except Exception as e:
            print(f"[PinsManager] Error deleting file: {e}")
            return False

    def get_all_pins(self, filename: str) -> List[Dict]:
        """
        Get all pins from a file.

        Args:
            filename: Name of the file

        Returns:
            List of pin dicts
        """
        print(f"[PinsManager] get_all_pins called with filename: '{filename}'")
        if not filename:
            print("[PinsManager] WARNING: Empty filename provided!")
            return []

        data = self.load_pins_file(filename)
        if data:
            pins = data.get("pins", [])
            print(f"[PinsManager] Returning {len(pins)} pins from file '{filename}'")
            return pins
        print(f"[PinsManager] No data loaded for file '{filename}'")
        return []

    def add_pin(self, filename: str, pin: Dict) -> Optional[str]:
        """
        Add a new pin to a file.

        Args:
            filename: Name of the file
            pin: Pin data (without id, will be generated)

        Returns:
            Pin ID if added successfully, None otherwise
        """
        data = self.load_pins_file(filename)
        if data is None:
            return None

        # Generate ID and timestamp if not present
        pin_id = str(uuid.uuid4())[:8]
        pin["id"] = pin_id

        if "timestamp" not in pin:
            pin["timestamp"] = datetime.now().isoformat()

        # Ensure style has defaults
        if "style" not in pin:
            pin["style"] = {}

        style = pin["style"]
        if "color" not in style:
            style["color"] = "red"
        if "icon" not in style:
            style["icon"] = "map-marker"
        if "labelVisible" not in style:
            style["labelVisible"] = False

        data["pins"].append(pin)

        if self.save_pins_file(filename, data):
            print(f"[PinsManager] Added pin '{pin.get('title', 'Untitled')}' (ID: {pin_id})")
            return pin_id
        return None

    def update_pin(self, filename: str, pin_id: str, updated_pin: Dict) -> bool:
        """
        Update an existing pin.

        Args:
            filename: Name of the file
            pin_id: ID of the pin to update
            updated_pin: New pin data

        Returns:
            True if updated successfully
        """
        data = self.load_pins_file(filename)
        if data is None:
            return False

        for i, pin in enumerate(data["pins"]):
            if pin.get("id") == pin_id:
                # Preserve ID
                updated_pin["id"] = pin_id
                data["pins"][i] = updated_pin
                print(f"[PinsManager] Updated pin ID: {pin_id}")
                return self.save_pins_file(filename, data)

        print(f"[PinsManager] Pin not found: {pin_id}")
        return False

    def delete_pin(self, filename: str, pin_id: str) -> bool:
        """
        Delete a pin from a file.

        Args:
            filename: Name of the file
            pin_id: ID of the pin to delete

        Returns:
            True if deleted successfully
        """
        data = self.load_pins_file(filename)
        if data is None:
            return False

        original_len = len(data["pins"])
        data["pins"] = [p for p in data["pins"] if p.get("id") != pin_id]

        if len(data["pins"]) < original_len:
            print(f"[PinsManager] Deleted pin ID: {pin_id}")
            return self.save_pins_file(filename, data)

        print(f"[PinsManager] Pin not found: {pin_id}")
        return False

    def get_pin_by_id(self, filename: str, pin_id: str) -> Optional[Dict]:
        """
        Get a specific pin by ID.

        Args:
            filename: Name of the file
            pin_id: ID of the pin

        Returns:
            Pin dict or None if not found
        """
        pins = self.get_all_pins(filename)
        for pin in pins:
            if pin.get("id") == pin_id:
                return pin
        return None

    def get_current_file(self) -> Optional[str]:
        """Get the currently loaded file name."""
        return self._current_file

    def set_current_file(self, filename: str) -> bool:
        """
        Set the current active file.

        Args:
            filename: Name of the file to set as current

        Returns:
            True if file exists and was set
        """
        if self.load_pins_file(filename) is not None:
            self._current_file = filename
            return True
        return False

    def clear_cache(self):
        """Clear the file cache."""
        self._cache.clear()
        print("[PinsManager] Cache cleared")

    def export_to_csv(self, filename: str, csv_path: Path) -> bool:
        """
        Export pins to CSV format.

        Args:
            filename: Name of the pin file
            csv_path: Path for the CSV output

        Returns:
            True if exported successfully
        """
        pins = self.get_all_pins(filename)
        if not pins:
            print("[PinsManager] No pins to export")
            return False

        try:
            import csv
            with open(csv_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                # Header
                writer.writerow(['ID', 'Title', 'Timestamp', 'Latitude', 'Longitude',
                               'Depth', 'Notes', 'Color', 'Icon', 'Label Visible'])
                # Data
                for pin in pins:
                    style = pin.get('style', {})
                    writer.writerow([
                        pin.get('id', ''),
                        pin.get('title', ''),
                        pin.get('timestamp', ''),
                        pin.get('lat', ''),
                        pin.get('lon', ''),
                        pin.get('depth', ''),
                        pin.get('notes', '').replace('\n', ' '),
                        style.get('color', ''),
                        style.get('icon', ''),
                        style.get('labelVisible', False)
                    ])
            print(f"[PinsManager] Exported {len(pins)} pins to {csv_path}")
            return True
        except Exception as e:
            print(f"[PinsManager] Error exporting to CSV: {e}")
            return False
