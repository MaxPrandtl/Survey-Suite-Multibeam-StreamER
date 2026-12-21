"""
Fused Data Reader
Reads pre-processed data from fused_fixes table (already converted by SINAPS)
"""

import sqlite3
from datetime import datetime
from typing import Dict, List, Optional
from src.data.database_config import DatabaseConfig


class FusedDataReader:
    """
    Reads fused (pre-processed) data from SINAPS database.

    Advantages over raw_fixes:
    - USBL data already converted to lat/lon by SINAPS
    - No runtime coordinate conversion needed
    - More accurate (SINAPS fusion algorithms)
    - Faster queries (less data to process)
    """

    # Fused data types (from fused_types table)
    TYPE_GEOD = 7   # lat, lon, alt (geographic coordinates)
    TYPE_GEODP = 8  # lat, lon, alt (projected)
    TYPE_VESSEL = 13  # roll, pitch, heading

    def __init__(self, db_path: str, config: DatabaseConfig):
        """
        Initialize reader.

        Args:
            db_path: Path to database
            config: DatabaseConfig instance with target information
        """
        self.db_path = db_path
        self.config = config
        self.conn = None
        self.cursor = None

    def connect(self) -> bool:
        """Connect to database"""
        try:
            self.conn = sqlite3.connect(self.db_path)
            self.cursor = self.conn.cursor()
            print(f"[FusedDataReader] Connected to {self.db_path}")
            return True
        except Exception as e:
            print(f"[FusedDataReader] Connection error: {e}")
            return False

    def disconnect(self):
        """Disconnect from database"""
        if self.conn:
            self.conn.close()
            self.conn = None
            self.cursor = None

    def get_fused_data_after(self, target_id: int, after_time: int = 0) -> List[Dict]:
        """
        Get fused data for a target after given timestamp.
        Returns data with lat/lon already converted.

        Args:
            target_id: Target ID
            after_time: Only get data with stime > this value

        Returns:
            List of fused data records with lat, lon, etc.
        """
        if not self.cursor:
            if not self.connect():
                return []

        try:
            # Query for geographic position data (type 7 or 8 = geod/geodp)
            query = """
            SELECT
                r.target_id,
                r.stime,
                f.type,
                f.v1 as lat,
                f.v2 as lon,
                f.v3 as alt_or_depth
            FROM fused_fixes f
            JOIN raw_fixes r ON f.raw_id = r.id
            WHERE r.target_id = ?
              AND r.stime > ?
              AND f.type IN (7, 8)
            ORDER BY r.stime ASC
            """

            self.cursor.execute(query, (target_id, after_time))
            rows = self.cursor.fetchall()

            if not rows:
                return []

            # Convert to list of dicts
            result = []
            for row in rows:
                record = {
                    'target_id': row[0],
                    'stime': row[1],
                    'timestamp': self._format_timestamp(row[1]),
                    'lat': row[3],
                    'lon': row[4],
                    'alt': row[5] if row[2] == 7 else None,  # alt for geod
                    'depth': row[5] if row[2] == 8 else None  # depth for geodp
                }
                result.append(record)

            return result

        except Exception as e:
            print(f"[FusedDataReader] Error reading fused data: {e}")
            import traceback
            traceback.print_exc()
            return []

    def get_vessel_data_after(self, target_id: int, after_time: int = 0) -> List[Dict]:
        """
        Get vessel position + attitude data after given timestamp.
        Combines geod (position) with vessel (roll/pitch/heading).

        Args:
            target_id: Vessel target ID
            after_time: Only get data with stime > this value

        Returns:
            List of vessel records with lat, lon, heading, roll, pitch
        """
        if not self.cursor:
            if not self.connect():
                return []

        try:
            # Get position data (geod)
            position_data = self.get_fused_data_after(target_id, after_time)

            if not position_data:
                return position_data

            # Get vessel attitude data (roll, pitch, heading)
            query = """
            SELECT
                r.stime,
                f.v1 as roll,
                f.v2 as pitch,
                f.v3 as heading
            FROM fused_fixes f
            JOIN raw_fixes r ON f.raw_id = r.id
            WHERE r.target_id = ?
              AND r.stime > ?
              AND f.type = 13
            ORDER BY r.stime ASC
            """

            self.cursor.execute(query, (target_id, after_time))
            attitude_rows = self.cursor.fetchall()

            # Create time-indexed dictionary for fast lookup
            attitude_by_time = {row[0]: {'roll': row[1], 'pitch': row[2], 'heading': row[3]}
                               for row in attitude_rows}

            # Merge attitude into position data
            for pos in position_data:
                # Find closest attitude data (within 5 seconds)
                attitude = self._find_closest_data(pos['stime'], attitude_by_time, max_diff=5000)
                if attitude:
                    pos['roll'] = attitude.get('roll')
                    pos['pitch'] = attitude.get('pitch')
                    pos['heading'] = attitude.get('heading')

            return position_data

        except Exception as e:
            print(f"[FusedDataReader] Error reading vessel data: {e}")
            import traceback
            traceback.print_exc()
            return []

    def get_usbl_data_after(self, target_id: int, after_time: int = 0) -> List[Dict]:
        """
        Get USBL target data after given timestamp.
        Returns lat/lon already converted by SINAPS.

        Args:
            target_id: USBL target ID
            after_time: Only get data with stime > this value

        Returns:
            List of USBL records with lat, lon, depth
        """
        # USBL data is stored as geod or geodp in fused_fixes
        return self.get_fused_data_after(target_id, after_time)

    def get_latest_timestamp_for_target(self, target_id: int) -> int:
        """Get the latest timestamp for a target"""
        if not self.cursor:
            if not self.connect():
                return 0

        try:
            query = """
            SELECT MAX(r.stime)
            FROM fused_fixes f
            JOIN raw_fixes r ON f.raw_id = r.id
            WHERE r.target_id = ?
            """
            self.cursor.execute(query, (target_id,))
            result = self.cursor.fetchone()
            return result[0] if result and result[0] else 0

        except Exception as e:
            print(f"[FusedDataReader] Error getting latest timestamp: {e}")
            return 0

    def _find_closest_data(self, target_time: int, data_by_time: Dict, max_diff: int = 5000) -> Optional[Dict]:
        """
        Find data closest in time to target_time.

        Args:
            target_time: Target timestamp
            data_by_time: Dictionary mapping timestamps to data
            max_diff: Maximum time difference in milliseconds

        Returns:
            Data dict if found within max_diff, None otherwise
        """
        if not data_by_time:
            return None

        # Find closest timestamp
        closest_time = min(data_by_time.keys(), key=lambda t: abs(t - target_time))

        # Check if within acceptable range
        if abs(closest_time - target_time) <= max_diff:
            return data_by_time[closest_time]

        return None

    def _format_timestamp(self, stime: int) -> str:
        """Convert millisecond timestamp to readable format"""
        try:
            dt = datetime.fromtimestamp(stime / 1000.0)
            return dt.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
        except:
            return str(stime)

    def get_time_range(self) -> Optional[tuple]:
        """Get time range of available fused data"""
        if not self.cursor:
            if not self.connect():
                return None

        try:
            query = """
            SELECT MIN(r.stime), MAX(r.stime)
            FROM fused_fixes f
            JOIN raw_fixes r ON f.raw_id = r.id
            """
            self.cursor.execute(query)
            result = self.cursor.fetchone()

            if result and result[0] and result[1]:
                return (result[0], result[1])

            return None

        except Exception as e:
            print(f"[FusedDataReader] Error getting time range: {e}")
            return None
