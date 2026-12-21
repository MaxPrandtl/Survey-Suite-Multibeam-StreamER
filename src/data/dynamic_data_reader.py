"""
Dynamic Data Reader
Reads data from SINAPS database based on actual sensor configuration
"""

import sqlite3
import time
from datetime import datetime
from typing import Dict, List, Optional
from src.data.database_config import DatabaseConfig


class DynamicDataReader:
    """
    Reads position data dynamically based on DatabaseConfig sensor detection.
    Adapts to whatever sensors are actually present in the database.
    """

    def __init__(self, db_path: str, config: DatabaseConfig):
        """
        Initialize reader.

        Args:
            db_path: Path to database
            config: DatabaseConfig instance with sensor information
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
            print(f"[DynamicDataReader] Connected to {self.db_path}")
            return True
        except Exception as e:
            print(f"[DynamicDataReader] Connection error: {e}")
            return False

    def disconnect(self):
        """Disconnect from database"""
        if self.conn:
            self.conn.close()
            self.conn = None
            self.cursor = None

    def get_target_data_after(self, target_id: int, after_time: int = 0) -> Dict[str, List[Dict]]:
        """
        Get all data for a target after given timestamp.
        Returns data organized by sensor type.

        Args:
            target_id: Target ID
            after_time: Only get data with stime > this value

        Returns:
            Dict with keys being data type names (e.g., 'gnss', 'vrs', 'usbl')
            and values being lists of data records
        """
        if not self.cursor:
            if not self.connect():
                return {}

        target = self.config.get_target_by_id(target_id)
        if not target:
            print(f"[DynamicDataReader] Target {target_id} not found in config")
            return {}

        sensors = target.get('sensors', [])
        if not sensors:
            print(f"[DynamicDataReader] No sensors found for target {target_id}")
            return {}

        result = {}

        try:
            # Read data for each sensor type
            for sensor in sensors:
                data_type_id = sensor['data_type_id']
                data_type_name = sensor['data_type_name']

                # Query data for this sensor type
                query = """
                SELECT stime, v1, v2, v3
                FROM raw_fixes
                WHERE target_id = ? AND type = ? AND stime > ?
                ORDER BY stime ASC
                """

                # Measure query performance
                query_start = time.perf_counter()
                self.cursor.execute(query, (target_id, data_type_id, after_time))
                rows = self.cursor.fetchall()
                query_time_ms = (time.perf_counter() - query_start) * 1000

                if rows:
                    data_list = []
                    for row in rows:
                        stime, v1, v2, v3 = row
                        record = {
                            'target_id': target_id,
                            'stime': stime,
                            'timestamp': self._format_timestamp(stime),
                            'data_type': data_type_name,
                            'data_type_id': data_type_id
                        }

                        # Add values with their proper names
                        if sensor['v1']:
                            record[sensor['v1']] = v1
                        if sensor['v2']:
                            record[sensor['v2']] = v2
                        if sensor['v3']:
                            record[sensor['v3']] = v3

                        data_list.append(record)

                    result[data_type_name] = data_list
                    # Print timing info only if query was slow (>50ms) or returned many rows (>10)
                    if query_time_ms > 50 or len(data_list) > 10:
                        print(f"[DynamicDataReader] Target {target_id} '{data_type_name}': {len(data_list)} records in {query_time_ms:.1f}ms")
                elif query_time_ms > 50:
                    # Empty result but slow query - this indicates missing index!
                    print(f"[DynamicDataReader] WARNING: Slow query ({query_time_ms:.1f}ms) for target {target_id} '{data_type_name}' with 0 results - missing index?")

            return result

        except Exception as e:
            print(f"[DynamicDataReader] Error reading data: {e}")
            import traceback
            traceback.print_exc()
            return {}

    def get_combined_target_data(self, target_id: int, after_time: int = 0) -> List[Dict]:
        """
        Get combined data for a target, merging all sensor types by timestamp.

        For vessels: Combines GNSS (lat/lon/alt) + VRS (roll/pitch) + heading
        For USBL: Returns USBL (x/y/z) data directly

        Args:
            target_id: Target ID
            after_time: Only get data with stime > this value

        Returns:
            List of combined records with all sensor data merged
        """
        # Get all sensor data
        sensor_data = self.get_target_data_after(target_id, after_time)

        if not sensor_data:
            return []

        target = self.config.get_target_by_id(target_id)

        # Determine what kind of target this is
        if target['is_vessel']:
            return self._combine_vessel_data(sensor_data)
        elif target['is_usbl']:
            return self._combine_usbl_data(sensor_data)
        else:
            # Unknown target type, return first available sensor data
            for data_type, records in sensor_data.items():
                return records
            return []

    def _combine_vessel_data(self, sensor_data: Dict[str, List[Dict]]) -> List[Dict]:
        """
        Combine vessel sensor data (GNSS + VRS + heading).

        Args:
            sensor_data: Dict of {data_type_name: [records]}

        Returns:
            List of combined records
        """
        # Get GNSS data as base (has position)
        gnss_data = sensor_data.get('gnss', [])
        if not gnss_data:
            print("[DynamicDataReader] No GNSS data for vessel")
            return []

        # Get other sensor data
        vrs_data = sensor_data.get('vrs', [])
        hdg_data = sensor_data.get('hdg', [])

        # Create time-indexed dictionaries for fast lookup
        vrs_by_time = {d['stime']: d for d in vrs_data} if vrs_data else {}
        hdg_by_time = {d['stime']: d for d in hdg_data} if hdg_data else {}

        combined = []
        for gnss in gnss_data:
            record = {
                'target_id': gnss['target_id'],
                'stime': gnss['stime'],
                'timestamp': gnss['timestamp'],
                'lat': gnss.get('lat', 0),
                'lon': gnss.get('lon', 0),
                'alt': gnss.get('alt', 0)
            }

            # Find closest VRS data (within 5 seconds)
            if vrs_by_time:
                vrs = self._find_closest_data(gnss['stime'], vrs_by_time, max_diff=5000)
                if vrs:
                    record['roll'] = vrs.get('roll', 0)
                    record['pitch'] = vrs.get('pitch', 0)

            # Find closest heading data (within 5 seconds)
            if hdg_by_time:
                hdg = self._find_closest_data(gnss['stime'], hdg_by_time, max_diff=5000)
                if hdg:
                    record['heading'] = hdg.get('heading', 0)

            combined.append(record)

        return combined

    def _combine_usbl_data(self, sensor_data: Dict[str, List[Dict]]) -> List[Dict]:
        """
        Get USBL data (x/y/z coordinates).

        Args:
            sensor_data: Dict of {data_type_name: [records]}

        Returns:
            List of USBL records
        """
        usbl_data = sensor_data.get('usbl', [])
        if not usbl_data:
            return []

        # Ensure x/y/z fields exist
        result = []
        for usbl in usbl_data:
            record = {
                'target_id': usbl['target_id'],
                'stime': usbl['stime'],
                'timestamp': usbl['timestamp'],
                'x': usbl.get('x', 0),
                'y': usbl.get('y', 0),
                'z': usbl.get('z', 0)
            }
            result.append(record)

        return result

    def _find_closest_data(self, target_time: int, data_by_time: Dict[int, Dict],
                          max_diff: int = 5000) -> Optional[Dict]:
        """
        Find the data record closest in time to target_time.

        Args:
            target_time: Target timestamp
            data_by_time: Dict of {stime: record}
            max_diff: Maximum time difference in milliseconds

        Returns:
            Closest record or None
        """
        if not data_by_time:
            return None

        closest_time = min(data_by_time.keys(), key=lambda t: abs(t - target_time))

        if abs(closest_time - target_time) <= max_diff:
            return data_by_time[closest_time]

        return None

    def _format_timestamp(self, stime: int) -> str:
        """Format timestamp from milliseconds to readable string"""
        try:
            dt = datetime.fromtimestamp(stime / 1000.0)
            return dt.strftime('%Y-%m-%d %H:%M:%S')
        except:
            return str(stime)

    def get_time_range(self) -> Optional[tuple]:
        """Get min and max timestamps from database"""
        if not self.cursor:
            if not self.connect():
                return None

        try:
            self.cursor.execute("""
                SELECT MIN(stime), MAX(stime)
                FROM raw_fixes
                WHERE stime > 0
            """)
            row = self.cursor.fetchone()
            if row and row[0] and row[1]:
                return (row[0], row[1])
            return None
        except Exception as e:
            print(f"[DynamicDataReader] Error getting time range: {e}")
            return None

    def get_latest_timestamp_for_target(self, target_id: int) -> int:
        """
        Get the most recent timestamp for a specific target.
        Used to initialize LIVE mode to start from latest data.

        Args:
            target_id: Target ID

        Returns:
            Latest timestamp (stime) or 0 if no data
        """
        if not self.cursor:
            if not self.connect():
                return 0

        try:
            self.cursor.execute("""
                SELECT MAX(stime)
                FROM raw_fixes
                WHERE target_id = ? AND stime > 0
            """, (target_id,))
            row = self.cursor.fetchone()
            if row and row[0]:
                return row[0]
            return 0
        except Exception as e:
            print(f"[DynamicDataReader] Error getting latest timestamp: {e}")
            return 0
