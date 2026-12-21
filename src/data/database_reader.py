"""
Database Reader
Reads vessel and drone position data from SINAPS SQLite database
"""

import sqlite3
from datetime import datetime
from typing import List, Dict, Optional, Tuple


class DatabaseReader:
    """
    Reads position data from SINAPS database format.

    Database structure:
    - raw_fixes: Position fixes with type, stime, mtime, v1, v2, v3
    - raw_types: Type definitions (GNSS, USBL, etc.)
    - targets: Target/device information
    - devices: Device information
    """

    # Raw fix types
    TYPE_NONE = 1
    TYPE_USBL = 2
    TYPE_VRS = 3
    TYPE_HDG = 4
    TYPE_GNSS = 5
    TYPE_PRESSURE = 6
    TYPE_TIME = 7
    TYPE_VESSEL = 8

    def __init__(self, db_path: str):
        """
        Initialize database reader.

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path
        self.conn = None
        self.cursor = None

        print(f"[DatabaseReader] Initialized for: {db_path}")

    def connect(self):
        """Connect to database"""
        try:
            self.conn = sqlite3.connect(self.db_path)
            self.cursor = self.conn.cursor()
            print(f"[DatabaseReader] Connected to database")
            return True
        except Exception as e:
            print(f"[DatabaseReader] Error connecting: {e}")
            return False

    def disconnect(self):
        """Disconnect from database"""
        if self.conn:
            self.conn.close()
            self.conn = None
            self.cursor = None
            print(f"[DatabaseReader] Disconnected")

    def get_vessel_gnss_data(self, limit: Optional[int] = None) -> List[Dict]:
        """
        Get all vessel GNSS position data.

        Args:
            limit: Maximum number of records to return (None = all)

        Returns:
            List of dicts with keys: lat, lon, alt, timestamp, device_id, target_id
        """
        if not self.cursor:
            if not self.connect():
                return []

        try:
            query = """
            SELECT
                id,
                target_id,
                device_id,
                stime,
                mtime,
                v1 as lat,
                v2 as lon,
                v3 as alt
            FROM raw_fixes
            WHERE type = ?
            ORDER BY stime ASC
            """

            if limit:
                query += f" LIMIT {limit}"

            self.cursor.execute(query, (self.TYPE_GNSS,))
            rows = self.cursor.fetchall()

            data = []
            for row in rows:
                data.append({
                    'id': row[0],
                    'target_id': row[1],
                    'device_id': row[2],
                    'stime': row[3],
                    'mtime': row[4],
                    'lat': row[5],
                    'lon': row[6],
                    'alt': row[7],
                    'timestamp': self._format_timestamp(row[3])
                })

            print(f"[DatabaseReader] Retrieved {len(data)} vessel GNSS records")
            return data

        except Exception as e:
            print(f"[DatabaseReader] Error reading vessel data: {e}")
            import traceback
            traceback.print_exc()
            return []

    def get_drone_usbl_data(self, limit: Optional[int] = None) -> List[Dict]:
        """
        Get all drone USBL position data.

        Args:
            limit: Maximum number of records to return (None = all)

        Returns:
            List of dicts with keys: x, y, z, timestamp, device_id, target_id
        """
        if not self.cursor:
            if not self.connect():
                return []

        try:
            query = """
            SELECT
                id,
                target_id,
                device_id,
                stime,
                mtime,
                v1 as x,
                v2 as y,
                v3 as z
            FROM raw_fixes
            WHERE type = ?
            ORDER BY stime ASC
            """

            if limit:
                query += f" LIMIT {limit}"

            self.cursor.execute(query, (self.TYPE_USBL,))
            rows = self.cursor.fetchall()

            data = []
            for row in rows:
                data.append({
                    'id': row[0],
                    'target_id': row[1],
                    'device_id': row[2],
                    'stime': row[3],
                    'mtime': row[4],
                    'x': row[5],
                    'y': row[6],
                    'z': row[7],
                    'timestamp': self._format_timestamp(row[3])
                })

            print(f"[DatabaseReader] Retrieved {len(data)} drone USBL records")
            return data

        except Exception as e:
            print(f"[DatabaseReader] Error reading drone data: {e}")
            import traceback
            traceback.print_exc()
            return []

    def get_vessel_gnss_data_after(self, after_time: int) -> List[Dict]:
        """
        Get vessel GNSS data with stime > after_time (for LIVE mode incremental updates).

        Args:
            after_time: Timestamp in milliseconds - only get records newer than this

        Returns:
            List of dicts with vessel position data
        """
        if not self.cursor:
            if not self.connect():
                return []

        try:
            query = """
            SELECT
                id,
                target_id,
                device_id,
                stime,
                mtime,
                v1 as lat,
                v2 as lon,
                v3 as alt
            FROM raw_fixes
            WHERE type = ? AND stime > ?
            ORDER BY stime ASC
            """

            self.cursor.execute(query, (self.TYPE_GNSS, after_time))
            rows = self.cursor.fetchall()

            data = []
            for row in rows:
                data.append({
                    'id': row[0],
                    'target_id': row[1],
                    'device_id': row[2],
                    'stime': row[3],
                    'mtime': row[4],
                    'lat': row[5],
                    'lon': row[6],
                    'alt': row[7],
                    'timestamp': self._format_timestamp(row[3])
                })

            if data:
                print(f"[DatabaseReader] Retrieved {len(data)} NEW vessel GNSS records after {after_time}")
            return data

        except Exception as e:
            print(f"[DatabaseReader] Error reading new vessel data: {e}")
            import traceback
            traceback.print_exc()
            return []

    def get_drone_usbl_data_after(self, after_time: int) -> List[Dict]:
        """
        Get drone USBL data with stime > after_time (for LIVE mode incremental updates).

        Args:
            after_time: Timestamp in milliseconds - only get records newer than this

        Returns:
            List of dicts with drone position data
        """
        if not self.cursor:
            if not self.connect():
                return []

        try:
            query = """
            SELECT
                id,
                target_id,
                device_id,
                stime,
                mtime,
                v1 as x,
                v2 as y,
                v3 as z
            FROM raw_fixes
            WHERE type = ? AND stime > ?
            ORDER BY stime ASC
            """

            self.cursor.execute(query, (self.TYPE_USBL, after_time))
            rows = self.cursor.fetchall()

            data = []
            for row in rows:
                data.append({
                    'id': row[0],
                    'target_id': row[1],
                    'device_id': row[2],
                    'stime': row[3],
                    'mtime': row[4],
                    'x': row[5],
                    'y': row[6],
                    'z': row[7],
                    'timestamp': self._format_timestamp(row[3])
                })

            if data:
                print(f"[DatabaseReader] Retrieved {len(data)} NEW drone USBL records after {after_time}")
            return data

        except Exception as e:
            print(f"[DatabaseReader] Error reading new drone data: {e}")
            import traceback
            traceback.print_exc()
            return []

    def get_time_range(self) -> Optional[Tuple[int, int]]:
        """
        Get the time range of data in the database.

        Returns:
            Tuple of (min_stime, max_stime) or None if no data
        """
        if not self.cursor:
            if not self.connect():
                return None

        try:
            self.cursor.execute("""
                SELECT MIN(stime), MAX(stime)
                FROM raw_fixes
                WHERE type IN (?, ?)
            """, (self.TYPE_GNSS, self.TYPE_USBL))

            row = self.cursor.fetchone()
            if row and row[0] and row[1]:
                return (row[0], row[1])
            return None

        except Exception as e:
            print(f"[DatabaseReader] Error getting time range: {e}")
            return None

    def get_data_in_time_range(self, start_time: int, end_time: int) -> Tuple[List[Dict], List[Dict]]:
        """
        Get vessel and drone data within a specific time range.

        Args:
            start_time: Start timestamp (stime)
            end_time: End timestamp (stime)

        Returns:
            Tuple of (vessel_data, drone_data)
        """
        if not self.cursor:
            if not self.connect():
                return [], []

        try:
            # Get vessel data
            self.cursor.execute("""
                SELECT
                    id, target_id, device_id, stime, mtime,
                    v1 as lat, v2 as lon, v3 as alt
                FROM raw_fixes
                WHERE type = ? AND stime >= ? AND stime <= ?
                ORDER BY stime ASC
            """, (self.TYPE_GNSS, start_time, end_time))

            vessel_rows = self.cursor.fetchall()
            vessel_data = []
            for row in vessel_rows:
                vessel_data.append({
                    'id': row[0],
                    'target_id': row[1],
                    'device_id': row[2],
                    'stime': row[3],
                    'mtime': row[4],
                    'lat': row[5],
                    'lon': row[6],
                    'alt': row[7],
                    'timestamp': self._format_timestamp(row[3])
                })

            # Get drone data
            self.cursor.execute("""
                SELECT
                    id, target_id, device_id, stime, mtime,
                    v1 as x, v2 as y, v3 as z
                FROM raw_fixes
                WHERE type = ? AND stime >= ? AND stime <= ?
                ORDER BY stime ASC
            """, (self.TYPE_USBL, start_time, end_time))

            drone_rows = self.cursor.fetchall()
            drone_data = []
            for row in drone_rows:
                drone_data.append({
                    'id': row[0],
                    'target_id': row[1],
                    'device_id': row[2],
                    'stime': row[3],
                    'mtime': row[4],
                    'x': row[5],
                    'y': row[6],
                    'z': row[7],
                    'timestamp': self._format_timestamp(row[3])
                })

            print(f"[DatabaseReader] Time range data: {len(vessel_data)} vessels, {len(drone_data)} drones")
            return vessel_data, drone_data

        except Exception as e:
            print(f"[DatabaseReader] Error reading time range data: {e}")
            import traceback
            traceback.print_exc()
            return [], []

    def _format_timestamp(self, stime: int) -> str:
        """
        Format stime (milliseconds) to readable timestamp.

        Args:
            stime: Timestamp in milliseconds

        Returns:
            Formatted timestamp string
        """
        if not stime:
            return "N/A"

        try:
            dt = datetime.fromtimestamp(stime / 1000.0)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except:
            return f"stime:{stime}"

    def get_statistics(self) -> Dict:
        """
        Get database statistics.

        Returns:
            Dict with counts and info
        """
        if not self.cursor:
            if not self.connect():
                return {}

        try:
            stats = {}

            # Count vessel GNSS fixes
            self.cursor.execute("SELECT COUNT(*) FROM raw_fixes WHERE type = ?", (self.TYPE_GNSS,))
            stats['vessel_count'] = self.cursor.fetchone()[0]

            # Count drone USBL fixes
            self.cursor.execute("SELECT COUNT(*) FROM raw_fixes WHERE type = ?", (self.TYPE_USBL,))
            stats['drone_count'] = self.cursor.fetchone()[0]

            # Get time range
            time_range = self.get_time_range()
            if time_range:
                stats['start_time'] = self._format_timestamp(time_range[0])
                stats['end_time'] = self._format_timestamp(time_range[1])
                stats['duration_ms'] = time_range[1] - time_range[0]

            return stats

        except Exception as e:
            print(f"[DatabaseReader] Error getting statistics: {e}")
            return {}


# =============================================================================
# STANDALONE TEST
# =============================================================================

if __name__ == "__main__":
    import sys

    # Test with example database
    db_path = "data/databases/sinaps-20231002-115159.db"

    reader = DatabaseReader(db_path)

    # Get statistics
    print("\n" + "="*60)
    print("DATABASE STATISTICS")
    print("="*60)
    stats = reader.get_statistics()
    for key, value in stats.items():
        print(f"{key}: {value}")

    # Get sample vessel data
    print("\n" + "="*60)
    print("VESSEL GNSS DATA (first 5)")
    print("="*60)
    vessel_data = reader.get_vessel_gnss_data(limit=5)
    for v in vessel_data:
        print(f"  Lat: {v['lat']:.6f}, Lon: {v['lon']:.6f}, Time: {v['timestamp']}")

    # Get sample drone data
    print("\n" + "="*60)
    print("DRONE USBL DATA (first 5)")
    print("="*60)
    drone_data = reader.get_drone_usbl_data(limit=5)
    for d in drone_data:
        print(f"  X: {d['x']:.2f}, Y: {d['y']:.2f}, Z: {d['z']:.2f}, Time: {d['timestamp']}")

    reader.disconnect()
