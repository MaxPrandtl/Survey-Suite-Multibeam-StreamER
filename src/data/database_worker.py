"""
Database Worker
Background worker for reading database in Live and Replay modes
"""

from PySide6.QtCore import QThread, Signal, QTimer
from typing import Optional, List, Dict
import time

from .database_config import DatabaseConfig
from .dynamic_data_reader import DynamicDataReader
from .fused_data_reader import FusedDataReader
from .coordinate_converter import CoordinateConverter


class DatabaseWorker(QThread):
    """
    Background worker for database operations in REPLAY mode.

    Note: For LIVE monitoring, use WebSocketWorker instead.
    This worker is now dedicated to replaying historical data with playback controls.

    Signals:
        dataUpdated: Emitted when new data is available (vessel_data, drone_data)
        statisticsUpdated: Emitted when statistics change (stats_dict)
        error: Emitted on error (error_message)
        playbackProgress: Emitted during replay (current_time, total_time, progress_percent)
    """

    # Signals
    dataUpdated = Signal(list, list)  # vessel_data, drone_data
    missionSettingsUpdated = Signal(dict)  # mission settings (vessel/drone configs, time range, etc.)
    statisticsUpdated = Signal(dict)  # stats
    error = Signal(str)  # error_message
    playbackProgress = Signal(float, float, float)  # current_time, total_time, progress_percent (using float to avoid overflow)

    # Mode constant kept for compatibility (always REPLAY now)
    MODE_REPLAY = "replay"

    def __init__(self, db_path: str, config: DatabaseConfig, mode: str = MODE_REPLAY,
                 update_interval_ms: int = 100):
        """
        Initialize database worker.

        Args:
            db_path: Path to database file
            config: DatabaseConfig instance with target and sensor information
            mode: Operation mode (deprecated parameter, always REPLAY now)
            update_interval_ms: Update interval in milliseconds (default: 100ms = 10 Hz)
        """
        super().__init__()

        self.db_path = db_path
        self.config = config
        self.mode = mode
        self.reader = DynamicDataReader(db_path, config)
        self.fused_reader = FusedDataReader(db_path, config)  # For pre-processed data

        # Extract target IDs from config
        vessels = config.get_vessel_targets()
        usbl_targets = config.get_usbl_targets()

        self.vessel_ids = [v['id'] for v in vessels]
        self.drone_ids = [d['id'] for d in usbl_targets]

        print(f"[DatabaseWorker] Initialized in {mode} mode")
        print(f"[DatabaseWorker] Vessels: {self.vessel_ids}, Drones: {self.drone_ids}")

        # Control flags
        self.running = False
        self.paused = False

        # Live mode settings
        self.live_update_interval = update_interval_ms  # milliseconds (from settings or default 100ms)
        self.last_vessel_times = {vid: 0 for vid in self.vessel_ids}
        self.last_drone_times = {did: 0 for did in self.drone_ids}

        # Replay mode settings
        self.replay_speed = 1.0  # 1.0 = real-time, 2.0 = 2x speed, etc.
        self.replay_start_time = None
        self.replay_end_time = None
        self.replay_current_time = None
        self.replay_chunk_size = 100  # Records per update

        print(f"[DatabaseWorker] Initialized in {mode} mode")

    def set_mode(self, mode: str):
        """Change operation mode"""
        self.mode = mode
        print(f"[DatabaseWorker] Mode changed to: {mode}")

    def set_replay_speed(self, speed: float):
        """Set replay speed multiplier"""
        self.replay_speed = max(0.1, min(10.0, speed))
        print(f"[DatabaseWorker] Replay speed set to: {self.replay_speed}x")

    def set_update_interval(self, interval_ms: int):
        """
        Set update interval for live mode.

        Args:
            interval_ms: Update interval in milliseconds (min: 10ms, max: 60000ms)
        """
        self.live_update_interval = max(10, min(60000, interval_ms))
        print(f"[DatabaseWorker] Update interval set to: {self.live_update_interval}ms ({1000/self.live_update_interval:.1f} Hz)")

    def pause(self):
        """Pause operation"""
        self.paused = True
        print("[DatabaseWorker] Paused")

    def resume(self):
        """Resume operation"""
        self.paused = False
        print("[DatabaseWorker] Resumed")

    def stop(self):
        """Stop worker thread"""
        self.running = False
        self.wait()  # Wait for thread to finish
        print("[DatabaseWorker] Stopped")

    def _build_mission_settings(self) -> dict:
        """
        Build mission settings dictionary containing all static target information.
        This is emitted ONCE at the beginning and never changes.

        Returns:
            Dictionary containing vessel and drone configurations
        """
        vessels = []
        drones = []

        # Get vessel target configurations
        for vessel_id in self.vessel_ids:
            target = self.config.get_target_by_id(vessel_id)
            if target:
                # Build device list with positions
                devices = []
                device_refs = target.get('device_refs', [])
                # print(f"[DatabaseWorker] Vessel {vessel_id} has {len(device_refs)} device_refs: {device_refs}")

                # If no device_refs, get all devices for this target (including frame-based associations)
                if not device_refs:
                    all_devices = self.config.get_devices_for_target(vessel_id)
                    device_refs = [d['id'] for d in all_devices]
                    # print(f"[DatabaseWorker] No device_refs in target_params, using devices_for_target: {len(device_refs)} devices found: {device_refs}")

                    # If still no devices, try sensors
                    if not device_refs:
                        sensors = target.get('sensors', [])
                        # print(f"[DatabaseWorker] No device_refs, checking sensors: {len(sensors)} sensors found")
                        # Get unique device IDs from sensors
                        device_ids_from_sensors = list(set([s['device_id'] for s in sensors if s.get('device_id')]))
                        # print(f"[DatabaseWorker] Using {len(device_ids_from_sensors)} devices from sensors: {device_ids_from_sensors}")
                        device_refs = device_ids_from_sensors

                    # If still no devices but we have sensors, create virtual devices from sensor names
                    if not device_refs and sensors:
                        # print(f"[DatabaseWorker] Creating virtual devices from sensor names")
                        # Group sensors by device name
                        device_map = {}
                        for sensor in sensors:
                            dev_name = sensor.get('device_name', 'Unknown')
                            dev_id = sensor.get('device_id')
                            if dev_id and dev_id not in device_map:
                                device_map[dev_id] = dev_name

                        # Create devices for each unique device
                        for dev_id, dev_name in device_map.items():
                            # Estimate position based on device type
                            position = {'x': 0, 'y': 0, 'z': 0}  # Default: at CRP
                            dev_type = 'sensor'

                            # GNSS typically at bow (front)
                            if 'gnss' in dev_name.lower() or 'gps' in dev_name.lower() or 'trimble' in dev_name.lower():
                                position = {'x': 3.0, 'y': 0, 'z': 2.5}  # 3m forward from CRP, 2.5m above
                                dev_type = 'gnss'
                            # IMU/AHRS typically near center
                            elif 'imu' in dev_name.lower() or 'ahrs' in dev_name.lower() or 'dicam' in dev_name.lower():
                                position = {'x': -0.5, 'y': 0, 'z': 1.0}  # Slightly behind CRP, 1m above
                                dev_type = 'imu'

                            devices.append({
                                'id': dev_id,
                                'name': dev_name,
                                'type': dev_type,
                                'position': position
                            })
                            # print(f"[DatabaseWorker] Added virtual device: {dev_name} at position {position}")

                        # Skip the normal device_refs loop since we already added devices
                        device_refs = []

                for device_id in device_refs:
                    device_info = self.config.get_device_by_id(device_id)
                    # print(f"[DatabaseWorker] Device {device_id} info: {device_info}")
                    if device_info:
                        dev_name = device_info.get('name', f'Device {device_id}')
                        dev_type = device_info.get('type_name', 'unknown')

                        # print(f"[DatabaseWorker] Device {device_id} ({dev_name}): raw type_name = '{dev_type}'")

                        # Get position from database or estimate based on device name
                        position = device_info.get('position')
                        if not position:
                            # Estimate position based on device name
                            position = {'x': 0, 'y': 0, 'z': 0}  # Default at CRP

                            # GNSS typically at bow (front)
                            if 'gnss' in dev_name.lower() or 'gps' in dev_name.lower() or 'trimble' in dev_name.lower():
                                position = {'x': 3.0, 'y': 0, 'z': 2.5}  # 3m forward from CRP, 2.5m above
                                dev_type = 'gnss'  # Override type for proper coloring
                            # IMU/AHRS typically near center
                            elif 'imu' in dev_name.lower() or 'ahrs' in dev_name.lower() or 'dicam' in dev_name.lower():
                                position = {'x': -0.5, 'y': 0, 'z': 1.0}  # Slightly behind CRP, 1m above
                                dev_type = 'imu'  # Override type for proper coloring
                            # USBL
                            elif 'usbl' in dev_name.lower():
                                dev_type = 'usbl'  # Override type for proper coloring

                            # print(f"[DatabaseWorker] Estimated position for {dev_name}: {position}")
                        else:
                            # Position exists in database, but check if we need to normalize the type
                            # Override type based on device name for better color coding
                            if 'gnss' in dev_name.lower() or 'gps' in dev_name.lower() or 'trimble' in dev_name.lower():
                                dev_type = 'gnss'
                            elif 'imu' in dev_name.lower() or 'ahrs' in dev_name.lower() or 'dicam' in dev_name.lower():
                                dev_type = 'imu'
                            elif 'usbl' in dev_name.lower():
                                dev_type = 'usbl'
                            # print(f"[DatabaseWorker] Using database position for {dev_name}: {position}, normalized type: '{dev_type}'")

                        device_dict = {
                            'id': device_id,
                            'name': dev_name,
                            'type': dev_type,
                            'position': position
                        }
                        devices.append(device_dict)
                        # print(f"[DatabaseWorker] Added device: {device_dict}")

                vessel_dict = {
                    'id': vessel_id,
                    'name': target.get('name', f'Vessel {vessel_id}'),
                    'length': target.get('length'),
                    'width': target.get('width'),
                    'color': target.get('color', '#0000FF'),
                    'crp': target.get('crp', {'x': 0, 'y': 0, 'z': 0}),  # CRP in meters from stern
                    'devices': devices  # List of devices with positions
                }
                vessels.append(vessel_dict)
                # print(f"[DatabaseWorker] Vessel config: {vessel_dict}")

        # Get drone target configurations
        for drone_id in self.drone_ids:
            target = self.config.get_target_by_id(drone_id)
            if target:
                drones.append({
                    'id': drone_id,
                    'name': target.get('name', f'Drone {drone_id}'),
                    'color': target.get('color', '#FF0000'),
                    'device_refs': target.get('device_refs', [])
                })

        return {
            'vessels': vessels,
            'drones': drones,
            'time_range': self.config.time_range
        }

    def run(self):
        """Main worker thread loop"""
        self.running = True

        # Connect to database
        if not self.reader.connect():
            self.error.emit("Failed to connect to database")
            return

        # Emit mission settings ONCE at the beginning (these are constant)
        mission_settings = self._build_mission_settings()
        self.missionSettingsUpdated.emit(mission_settings)
        print(f"[DatabaseWorker] Mission settings emitted: {len(mission_settings.get('vessels', []))} vessels, {len(mission_settings.get('drones', []))} drones")

        # Get and emit statistics (basic stats)
        stats = {
            'vessels': len(self.vessel_ids),
            'drones': len(self.drone_ids),
            'time_range': self.config.time_range
        }
        self.statisticsUpdated.emit(stats)

        # Run replay mode (LIVE mode removed - use WebSocketWorker instead)
        self._run_replay_mode()

        # Disconnect from database
        self.reader.disconnect()
        print("[DatabaseWorker] Thread finished")

    # The following functions were removed as they were only used in _run_live_mode():
    # - _run_live_mode() - use WebSocketWorker for live monitoring instead
    # - _get_usbl_data_hybrid()
    # - _get_vessel_data_hybrid()
    # - _convert_usbl_to_latlon()
    # - _find_closest_vessel()

    def _run_replay_mode(self):
        """
        Replay mode: Play back historical data with temporal control.
        Respects original timing between data points.
        """
        print("[DatabaseWorker] Running in REPLAY mode")

        # Get time range
        time_range = self.reader.get_time_range()
        if not time_range:
            self.error.emit("No data found in database")
            return

        self.replay_start_time = time_range[0]
        self.replay_end_time = time_range[1]
        self.replay_current_time = self.replay_start_time

        total_duration = self.replay_end_time - self.replay_start_time

        print(f"[DatabaseWorker] Replay range: {self.replay_start_time} to {self.replay_end_time}")
        print(f"[DatabaseWorker] Total duration: {total_duration}ms")

        # Read all data at once for replay
        vessel_data = self.reader.get_vessel_gnss_data()
        drone_data = self.reader.get_drone_usbl_data()

        if not vessel_data and not drone_data:
            self.error.emit("No vessel or drone data found")
            return

        # Create timeline of all events
        timeline = []

        for v in vessel_data:
            timeline.append({
                'time': v['stime'],
                'type': 'vessel',
                'data': v
            })

        for d in drone_data:
            timeline.append({
                'time': d['stime'],
                'type': 'drone',
                'data': d
            })

        # Sort by time
        timeline.sort(key=lambda x: x['time'])

        print(f"[DatabaseWorker] Timeline has {len(timeline)} events")

        # Playback loop
        last_real_time = time.time()
        last_sim_time = self.replay_start_time

        current_vessels = []
        current_drones = []

        timeline_index = 0

        while self.running and timeline_index < len(timeline):
            if self.paused:
                # While paused, just sleep
                self.msleep(100)
                last_real_time = time.time()
                continue

            # Calculate how much simulation time has passed
            current_real_time = time.time()
            real_time_delta = (current_real_time - last_real_time) * 1000  # ms
            sim_time_delta = real_time_delta * self.replay_speed

            self.replay_current_time = last_sim_time + int(sim_time_delta)

            # Process all events up to current time
            events_processed = 0
            while timeline_index < len(timeline):
                event = timeline[timeline_index]

                if event['time'] > self.replay_current_time:
                    break

                # Add event to current data - accumulate all positions for trajectory
                if event['type'] == 'vessel':
                    current_vessels.append(event['data'])
                elif event['type'] == 'drone':
                    current_drones.append(event['data'])

                timeline_index += 1
                events_processed += 1

            # Emit update if we processed any events
            if events_processed > 0:
                self.dataUpdated.emit(current_vessels, current_drones)

            # Emit progress
            progress = ((self.replay_current_time - self.replay_start_time) / total_duration) * 100
            self.playbackProgress.emit(self.replay_current_time, self.replay_end_time, progress)

            # Update timers
            last_real_time = current_real_time
            last_sim_time = self.replay_current_time

            # Check if we reached the end
            if self.replay_current_time >= self.replay_end_time:
                print("[DatabaseWorker] Replay finished")
                break

            # Sleep a bit to avoid burning CPU
            self.msleep(50)

        # Emit final progress
        self.playbackProgress.emit(self.replay_end_time, self.replay_end_time, 100.0)
        print("[DatabaseWorker] Replay complete")


# =============================================================================
# STANDALONE TEST
# =============================================================================

if __name__ == "__main__":
    import sys
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)

    # Test replay mode
    db_path = "data/databases/sinaps-20231002-115159.db"

    worker = DatabaseWorker(db_path, mode=DatabaseWorker.MODE_REPLAY)
    worker.set_replay_speed(5.0)  # 5x speed

    def on_data_updated(vessel_data, drone_data):
        print(f"Data update: {len(vessel_data)} vessels, {len(drone_data)} drones")

    def on_progress(current, total, percent):
        print(f"Progress: {percent:.1f}%")

    def on_stats(stats):
        print(f"Statistics: {stats}")

    worker.dataUpdated.connect(on_data_updated)
    worker.playbackProgress.connect(on_progress)
    worker.statisticsUpdated.connect(on_stats)

    worker.start()

    sys.exit(app.exec())
