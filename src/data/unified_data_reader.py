"""
Unified Data Reader
Reads and combines GNSS, heading, and USBL data from SINAPS database
"""

import sqlite3
from typing import Dict, List, Optional
from datetime import datetime


class UnifiedDataReader:
    """
    Reads position data from SINAPS database and combines related data types.
    For vessels: combines GNSS (lat/lon) with heading
    For USBL: reads x/y/z coordinates
    """

    # Data type IDs from raw_types table
    TYPE_GNSS = 5  # lat, lon, alt
    TYPE_HDG = 4   # heading
    TYPE_VRS = 3   # roll, pitch
    TYPE_USBL = 2  # x, y, z

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = None
        self.cursor = None

    def connect(self) -> bool:
        """Connect to database"""
        try:
            self.conn = sqlite3.connect(self.db_path)
            self.cursor = self.conn.cursor()
            print(f"[UnifiedDataReader] Connected to {self.db_path}")
            return True
        except Exception as e:
            print(f"[UnifiedDataReader] Connection error: {e}")
            return False

    def disconnect(self):
        """Disconnect from database"""
        if self.conn:
            self.conn.close()
            self.conn = None
            self.cursor = None

    def get_vessel_data_after(self, target_id: int, after_time: int = 0) -> List[Dict]:
        """
        Get vessel data (GNSS + heading combined) for positions after given timestamp.

        Args:
            target_id: Target ID of the vessel
            after_time: Only get data with stime > this value

        Returns:
            List of dicts with: {lat, lon, alt, heading, stime, timestamp}
        """
        if not self.cursor:
            if not self.connect():
                return []

        try:
            # Get GNSS positions
            query_gnss = """
            SELECT stime, v1 as lat, v2 as lon, v3 as alt
            FROM raw_fixes
            WHERE target_id = ? AND type = ? AND stime > ?
            ORDER BY stime ASC
            """
            self.cursor.execute(query_gnss, (target_id, self.TYPE_GNSS, after_time))
            gnss_data = {}
            for row in self.cursor.fetchall():
                stime, lat, lon, alt = row
                gnss_data[stime] = {'lat': lat, 'lon': lon, 'alt': alt}

            # Get heading data for same time range
            if gnss_data:
                min_time = min(gnss_data.keys())
                max_time = max(gnss_data.keys())

                query_hdg = """
                SELECT stime, v1 as heading
                FROM raw_fixes
                WHERE target_id = ? AND type = ? AND stime >= ? AND stime <= ?
                ORDER BY stime ASC
                """
                self.cursor.execute(query_hdg, (target_id, self.TYPE_HDG, min_time, max_time))

                heading_data = {}
                for row in self.cursor.fetchall():
                    stime, heading = row
                    heading_data[stime] = heading

            # Combine GNSS with closest heading
            combined = []
            for stime, gnss in gnss_data.items():
                # Find closest heading
                heading = self._find_closest_heading(stime, heading_data)

                combined.append({
                    'target_id': target_id,
                    'stime': stime,
                    'timestamp': self._format_timestamp(stime),
                    'lat': gnss['lat'],
                    'lon': gnss['lon'],
                    'alt': gnss['alt'],
                    'heading': heading
                })

            if combined:
                print(f"[UnifiedDataReader] Got {len(combined)} vessel positions for target {target_id}")

            return combined

        except Exception as e:
            print(f"[UnifiedDataReader] Error reading vessel data: {e}")
            import traceback
            traceback.print_exc()
            return []

    def get_usbl_data_after(self, target_id: int, after_time: int = 0) -> List[Dict]:
        """
        Get USBL data (x, y, z) for positions after given timestamp.

        Args:
            target_id: Target ID of the USBL target
            after_time: Only get data with stime > this value

        Returns:
            List of dicts with: {x, y, z, stime, timestamp}
        """
        if not self.cursor:
            if not self.connect():
                return []

        try:
            query = """
            SELECT stime, v1 as x, v2 as y, v3 as z
            FROM raw_fixes
            WHERE target_id = ? AND type = ? AND stime > ?
            ORDER BY stime ASC
            """
            self.cursor.execute(query, (target_id, self.TYPE_USBL, after_time))

            data = []
            for row in self.cursor.fetchall():
                stime, x, y, z = row
                data.append({
                    'target_id': target_id,
                    'stime': stime,
                    'timestamp': self._format_timestamp(stime),
                    'x': x,
                    'y': y,
                    'z': z
                })

            if data:
                print(f"[UnifiedDataReader] Got {len(data)} USBL positions for target {target_id}")

            return data

        except Exception as e:
            print(f"[UnifiedDataReader] Error reading USBL data: {e}")
            import traceback
            traceback.print_exc()
            return []

    def _find_closest_heading(self, target_time: int, heading_data: Dict[int, float]) -> Optional[float]:
        """
        Find the heading value closest in time to target_time.

        Args:
            target_time: Target timestamp
            heading_data: Dict of {stime: heading}

        Returns:
            Heading value or None
        """
        if not heading_data:
            return None

        # Find closest time
        closest_time = min(heading_data.keys(), key=lambda t: abs(t - target_time))

        # Only use if within 5 seconds (5000ms)
        if abs(closest_time - target_time) <= 5000:
            return heading_data[closest_time]

        return None

    def _format_timestamp(self, stime: int) -> str:
        """
        Format timestamp from milliseconds to readable string.

        Args:
            stime: Timestamp in milliseconds since epoch

        Returns:
            Formatted timestamp string
        """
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
            print(f"[UnifiedDataReader] Error getting time range: {e}")
            return None
