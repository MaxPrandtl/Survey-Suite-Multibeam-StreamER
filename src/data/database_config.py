"""
Database Configuration Reader
Reads SINAPS database structure to identify targets and data types
"""

import sqlite3
from typing import Dict, List, Optional, Tuple


class DatabaseConfig:
    """
    Reads and stores configuration from SINAPS database.
    Identifies active targets (vessels and drones) and available data types.
    Automatically detects which sensors are associated with each target.
    """

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.targets = {}  # {target_id: {name, type, color, sensors: [...], ...}}
        self.data_types = {}  # {type_id: {name, v1_name, v2_name, v3_name}}
        self.devices = {}  # {device_id: {name, type, ...}}
        self.time_range = None  # (min_stime, max_stime)

    def read_config(self) -> bool:
        """
        Read database configuration including targets, devices, and sensor mappings.

        Returns:
            bool: True if successful, False otherwise
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Read targets (only active ones, not removed)
            cursor.execute("""
                SELECT t.id, t.type, t.name, t.color, t.length, tt.name as type_name
                FROM targets t
                LEFT JOIN targets_types tt ON t.type = tt.id
                WHERE t.removed = 0 AND t.active = 1
            """)

            for row in cursor.fetchall():
                target_id, target_type, name, color, length, type_name = row
                self.targets[target_id] = {
                    'id': target_id,
                    'type': target_type,
                    'type_name': type_name,
                    'name': name,
                    'color': color,
                    'length': length,
                    'is_vessel': type_name == 'vessel',
                    'is_usbl': 'usbl' in type_name.lower() if type_name else False,
                    'sensors': []  # Will be populated below
                }

            print(f"[DatabaseConfig] Found {len(self.targets)} active targets:")
            for tid, tinfo in self.targets.items():
                print(f"  - ID {tid}: {tinfo['name']} ({tinfo['type_name']})")

            # Read target parameters (dimensions and CRP positions)
            cursor.execute("""
                SELECT tp.target_id, td.name, tp.value, tp.idx
                FROM targets_params tp
                JOIN targets_dict td ON tp.name = td.id
                WHERE tp.target_id IN (SELECT id FROM targets WHERE removed = 0 AND active = 1)
                ORDER BY tp.target_id, td.name, tp.idx
            """)

            # Parse parameters by target
            target_params = {}
            for row in cursor.fetchall():
                target_id, param_name, value, idx = row
                if target_id not in target_params:
                    target_params[target_id] = {}
                if param_name not in target_params[target_id]:
                    target_params[target_id][param_name] = []
                target_params[target_id][param_name].append((idx, value))

            # Add parameters to targets
            for target_id, params in target_params.items():
                if target_id in self.targets:
                    # Parse dimensions (dim)
                    if 'dim' in params:
                        dim_values = sorted(params['dim'], key=lambda x: x[0] if x[0] is not None else 0)
                        if len(dim_values) >= 2:
                            # First dim is width, second is length (from targets_params, overrides targets.length)
                            self.targets[target_id]['width'] = dim_values[0][1]
                            self.targets[target_id]['length'] = dim_values[1][1]  # Override with correct length from targets_params
                        elif len(dim_values) == 1:
                            self.targets[target_id]['width'] = dim_values[0][1]

                    # Parse CRP positions (crp)
                    if 'crp' in params:
                        crp_values = sorted(params['crp'], key=lambda x: x[0] if x[0] is not None else 0)
                        crp_coords = [v[1] for v in crp_values]
                        self.targets[target_id]['crp'] = {
                            'x': crp_coords[0] if len(crp_coords) > 0 else 0.0,
                            'y': crp_coords[1] if len(crp_coords) > 1 else 0.0,
                            'z': crp_coords[2] if len(crp_coords) > 2 else 0.0
                        }

                    # Parse device references (device)
                    if 'device' in params:
                        device_refs = [v[1] for v in params['device']]
                        self.targets[target_id]['device_refs'] = device_refs

            print(f"\n[DatabaseConfig] Target dimensions and CRP:")
            for tid, tinfo in self.targets.items():
                width = tinfo.get('width', 'N/A')
                length = tinfo.get('length', 'N/A')
                crp = tinfo.get('crp')
                device_refs = tinfo.get('device_refs', [])
                print(f"  - ID {tid} ({tinfo['name']}): {length}m x {width}m", end='')
                if crp:
                    print(f", CRP: ({crp['x']:.2f}, {crp['y']:.2f}, {crp['z']:.2f})", end='')
                print(f", Devices: {device_refs}")

            # Read devices
            cursor.execute("""
                SELECT d.id, d.type, d.name, dt.name as type_name, d.frame
                FROM devices d
                LEFT JOIN devices_types dt ON d.type = dt.id
                WHERE d.removed = 0
            """)
            for row in cursor.fetchall():
                device_id, device_type, name, type_name, frame_id = row
                self.devices[device_id] = {
                    'id': device_id,
                    'type': device_type,
                    'type_name': type_name,
                    'name': name,
                    'frame': frame_id  # Which target this device is attached to
                }

            # Read device parameters (positions relative to target)
            cursor.execute("""
                SELECT dp.device_id, dd.name, dp.value, dp.idx
                FROM devices_params dp
                JOIN devices_dict dd ON dp.name = dd.id
                WHERE dp.device_id IN (SELECT id FROM devices WHERE removed = 0)
                ORDER BY dp.device_id, dd.name, dp.idx
            """)

            # Parse device parameters
            device_params = {}
            for row in cursor.fetchall():
                device_id, param_name, value, idx = row
                if device_id not in device_params:
                    device_params[device_id] = {}
                if param_name not in device_params[device_id]:
                    device_params[device_id][param_name] = []
                device_params[device_id][param_name].append((idx, value))

            # Add parameters to devices
            for device_id, params in device_params.items():
                if device_id in self.devices:
                    # Parse device position (offset) - offset from CRP in meters
                    if 'offset' in params:
                        offset_values = sorted(params['offset'], key=lambda x: x[0] if x[0] is not None else 0)
                        offset_coords = [v[1] for v in offset_values]
                        self.devices[device_id]['position'] = {
                            'x': offset_coords[0] if len(offset_coords) > 0 else 0.0,
                            'y': offset_coords[1] if len(offset_coords) > 1 else 0.0,
                            'z': offset_coords[2] if len(offset_coords) > 2 else 0.0
                        }
                        print(f"[DatabaseConfig] Device {device_id} offset from CRP: ({offset_coords[0]:.2f}, {offset_coords[1]:.2f}, {offset_coords[2]:.2f})")

            print(f"\n[DatabaseConfig] Device positions:")
            for did, dinfo in self.devices.items():
                pos = dinfo.get('position')
                if pos:
                    print(f"  - Device {did} ({dinfo['name']}): ({pos['x']:.2f}, {pos['y']:.2f}, {pos['z']:.2f}) m from CRP")

            # Read data types
            cursor.execute("SELECT id, name, v1, v2, v3 FROM raw_types")
            for row in cursor.fetchall():
                type_id, name, v1, v2, v3 = row
                self.data_types[type_id] = {
                    'id': type_id,
                    'name': name,
                    'v1': v1,
                    'v2': v2,
                    'v3': v3
                }

            # Read sensor associations: which devices produce which data types for which targets
            cursor.execute("""
                SELECT rf.target_id, rf.device_id, d.name, rf.type, rt.name, rt.v1, rt.v2, rt.v3, COUNT(*) as count
                FROM raw_fixes rf
                LEFT JOIN devices d ON rf.device_id = d.id
                LEFT JOIN raw_types rt ON rf.type = rt.id
                WHERE rf.target_id IN (SELECT id FROM targets WHERE removed = 0 AND active = 1)
                GROUP BY rf.target_id, rf.device_id, rf.type
                ORDER BY rf.target_id, rf.device_id, rf.type
            """)

            for row in cursor.fetchall():
                target_id, device_id, device_name, data_type_id, data_type_name, v1, v2, v3, count = row

                if target_id in self.targets:
                    sensor_info = {
                        'device_id': device_id,
                        'device_name': device_name if device_name else 'Unknown',
                        'data_type_id': data_type_id,
                        'data_type_name': data_type_name if data_type_name else 'unknown',
                        'v1': v1,
                        'v2': v2,
                        'v3': v3,
                        'record_count': count
                    }
                    self.targets[target_id]['sensors'].append(sensor_info)

            # Print sensor summary
            print(f"\n[DatabaseConfig] Sensor associations:")
            for tid, tinfo in self.targets.items():
                print(f"  Target {tid} ({tinfo['name']}):")
                if tinfo['sensors']:
                    for sensor in tinfo['sensors']:
                        print(f"    - {sensor['device_name']} -> Type {sensor['data_type_id']} ({sensor['data_type_name']}): {sensor['record_count']} records")
                else:
                    print(f"    - No sensors/data found")

            # Read time range
            cursor.execute("""
                SELECT MIN(stime), MAX(stime)
                FROM raw_fixes
                WHERE stime > 0
            """)
            row = cursor.fetchone()
            if row and row[0] and row[1]:
                self.time_range = (row[0], row[1])
                print(f"\n[DatabaseConfig] Time range: {row[0]} to {row[1]}")

            conn.close()
            return True

        except Exception as e:
            print(f"[DatabaseConfig] Error reading config: {e}")
            import traceback
            traceback.print_exc()
            return False

    def get_vessel_targets(self) -> List[Dict]:
        """Get list of vessel targets"""
        return [t for t in self.targets.values() if t['is_vessel']]

    def get_usbl_targets(self) -> List[Dict]:
        """Get list of USBL targets"""
        return [t for t in self.targets.values() if t['is_usbl']]

    def get_all_targets(self) -> List[Dict]:
        """Get list of all targets"""
        return list(self.targets.values())

    def get_target_by_id(self, target_id: int) -> Optional[Dict]:
        """Get target info by ID"""
        return self.targets.get(target_id)

    def get_data_type_info(self, type_id: int) -> Optional[Dict]:
        """Get data type info by ID"""
        return self.data_types.get(type_id)

    def get_target_sensors(self, target_id: int) -> List[Dict]:
        """
        Get all sensors associated with a target.

        Args:
            target_id: Target ID

        Returns:
            List of sensor dicts with device_id, device_name, data_type_id, etc.
        """
        target = self.targets.get(target_id)
        if target:
            return target.get('sensors', [])
        return []

    def get_target_sensor_by_type(self, target_id: int, data_type_name: str) -> Optional[Dict]:
        """
        Get a specific sensor for a target by data type name.

        Args:
            target_id: Target ID
            data_type_name: Data type name (e.g., 'gnss', 'usbl', 'vrs')

        Returns:
            Sensor dict or None
        """
        sensors = self.get_target_sensors(target_id)
        for sensor in sensors:
            if sensor['data_type_name'] == data_type_name:
                return sensor
        return None

    def has_data_type(self, target_id: int, data_type_name: str) -> bool:
        """
        Check if a target has a specific data type.

        Args:
            target_id: Target ID
            data_type_name: Data type name (e.g., 'gnss', 'usbl', 'vrs')

        Returns:
            True if target has this data type
        """
        return self.get_target_sensor_by_type(target_id, data_type_name) is not None

    def get_device_by_id(self, device_id: int) -> Optional[Dict]:
        """
        Get device info by ID.

        Args:
            device_id: Device ID

        Returns:
            Device dict with name, type, position, etc. or None
        """
        return self.devices.get(device_id)

    def get_devices_for_target(self, target_id: int) -> List[Dict]:
        """
        Get all devices associated with a target.
        Includes devices referenced in target_params AND devices with matching frame ID.

        Args:
            target_id: Target ID

        Returns:
            List of device dicts
        """
        target = self.targets.get(target_id)
        if not target:
            return []

        # Get device IDs from target_params
        device_ids = set(target.get('device_refs', []))

        # Also include devices with matching frame
        for device_id, device_info in self.devices.items():
            if device_info.get('frame') == target_id:
                device_ids.add(device_id)

        # Return full device info for each device ID
        return [self.devices[did] for did in device_ids if did in self.devices]
