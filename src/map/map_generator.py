"""
Map Generator
Generates Folium HTML maps from vessel/drone/pin data
"""

import folium
from folium import plugins


class MapGenerator:
    """
    Generates interactive Folium maps with vessel, drone, and pin markers.
    """

    # Default colors for markers
    VESSEL_COLOR = 'blue'
    DRONE_COLOR = 'red'
    PIN_COLOR = 'green'

    @staticmethod
    def generate(vessel_data=None, drone_data=None, pins=None, settings=None):
        """
        Generate Folium map HTML from data.

        Args:
            vessel_data: List of dicts with keys: lat, lon, mmsi, timestamp, etc.
            drone_data: List of dicts with keys: lat, lon, drone_id, timestamp, etc.
            pins: List of dicts with keys: lat, lon, label, description
            settings: SettingsManager instance (optional)

        Returns:
            str: HTML string of the generated map
        """
        vessel_data = vessel_data or []
        drone_data = drone_data or []
        pins = pins or []

        # Determine map center
        center_lat, center_lon = MapGenerator._calculate_center(
            vessel_data, drone_data, pins
        )

        # Create map
        m = folium.Map(
            location=[center_lat, center_lon],
            zoom_start=10,
            tiles='OpenStreetMap'
        )

        # Add vessel trajectory (polyline) if multiple points
        if len(vessel_data) > 1:
            MapGenerator._add_vessel_trajectory(m, vessel_data)

        # Add vessel markers (only last position or all if few points)
        if len(vessel_data) <= 10:
            # Show all markers if few points
            for vessel in vessel_data:
                MapGenerator._add_vessel_marker(m, vessel)
        else:
            # Show only last position marker if many points
            if vessel_data:
                MapGenerator._add_vessel_marker(m, vessel_data[-1], is_current=True)

        # Add drone trajectory (polyline) if multiple points
        if len(drone_data) > 1:
            MapGenerator._add_drone_trajectory(m, drone_data)

        # Add drone markers (only last position or all if few points)
        if len(drone_data) <= 10:
            for drone in drone_data:
                MapGenerator._add_drone_marker(m, drone)
        else:
            if drone_data:
                MapGenerator._add_drone_marker(m, drone_data[-1], is_current=True)

        # Add manual pins
        for pin in pins:
            MapGenerator._add_pin_marker(m, pin)

        # Add distance measurement tool
        plugins.MeasureControl(
            position='topleft',
            primary_length_unit='meters',
            secondary_length_unit='kilometers'
        ).add_to(m)

        # Add fullscreen button
        plugins.Fullscreen(
            position='topleft',
            title='Fullscreen',
            force_separate_button=True
        ).add_to(m)

        # Generate HTML
        html = m._repr_html_()

        return html

    @staticmethod
    def _calculate_center(vessel_data, drone_data, pins):
        """Calculate the center point of all markers"""
        all_lats = []
        all_lons = []

        # Collect all coordinates
        for vessel in vessel_data:
            if 'lat' in vessel and 'lon' in vessel:
                all_lats.append(vessel['lat'])
                all_lons.append(vessel['lon'])

        for drone in drone_data:
            if 'lat' in drone and 'lon' in drone:
                all_lats.append(drone['lat'])
                all_lons.append(drone['lon'])

        for pin in pins:
            if 'lat' in pin and 'lon' in pin:
                all_lats.append(pin['lat'])
                all_lons.append(pin['lon'])

        # Calculate center
        if all_lats and all_lons:
            center_lat = sum(all_lats) / len(all_lats)
            center_lon = sum(all_lons) / len(all_lons)
        else:
            # Default: Mediterranean Sea
            center_lat, center_lon = 40.0, 15.0

        return center_lat, center_lon

    @staticmethod
    def _add_vessel_trajectory(map_obj, vessel_data):
        """Add vessel trajectory as a polyline"""
        points = []
        for v in vessel_data:
            lat = v.get('lat')
            lon = v.get('lon')
            if lat is not None and lon is not None:
                points.append([lat, lon])

        if len(points) > 1:
            folium.PolyLine(
                points,
                color='blue',
                weight=2,
                opacity=0.7,
                tooltip="Vessel trajectory"
            ).add_to(map_obj)

    @staticmethod
    def _add_vessel_marker(map_obj, vessel, is_current=False):
        """Add a vessel marker to the map"""
        lat = vessel.get('lat')
        lon = vessel.get('lon')

        if lat is None or lon is None:
            return

        # Create popup content
        status = "CURRENT POSITION" if is_current else "Position"
        popup_html = f"""
        <b>Vessel - {status}</b><br>
        <b>MMSI:</b> {vessel.get('mmsi', 'N/A')}<br>
        <b>Lat:</b> {lat:.6f}<br>
        <b>Lon:</b> {lon:.6f}<br>
        <b>Timestamp:</b> {vessel.get('timestamp', 'N/A')}<br>
        """

        if 'speed' in vessel:
            popup_html += f"<b>Speed:</b> {vessel['speed']} knots<br>"
        if 'course' in vessel:
            popup_html += f"<b>Course:</b> {vessel['course']}&deg;<br>"

        # Create marker (larger if current position)
        icon_color = 'darkblue' if is_current else MapGenerator.VESSEL_COLOR
        folium.Marker(
            location=[lat, lon],
            popup=folium.Popup(popup_html, max_width=250),
            tooltip=f"Vessel {vessel.get('mmsi', 'N/A')} {'(NOW)' if is_current else ''}",
            icon=folium.Icon(color=icon_color, icon='ship', prefix='fa')
        ).add_to(map_obj)

    @staticmethod
    def _add_drone_trajectory(map_obj, drone_data):
        """Add drone trajectory as a polyline"""
        points = []
        for d in drone_data:
            lat = d.get('lat')
            lon = d.get('lon')
            if lat is not None and lon is not None:
                points.append([lat, lon])

        if len(points) > 1:
            folium.PolyLine(
                points,
                color='red',
                weight=2,
                opacity=0.7,
                tooltip="Drone trajectory"
            ).add_to(map_obj)

    @staticmethod
    def _add_drone_marker(map_obj, drone, is_current=False):
        """Add a drone marker to the map"""
        lat = drone.get('lat')
        lon = drone.get('lon')

        if lat is None or lon is None:
            return

        # Create popup content
        status = "CURRENT POSITION" if is_current else "Position"
        popup_html = f"""
        <b>Drone - {status}</b><br>
        <b>ID:</b> {drone.get('drone_id', 'N/A')}<br>
        <b>Lat:</b> {lat:.6f}<br>
        <b>Lon:</b> {lon:.6f}<br>
        <b>Timestamp:</b> {drone.get('timestamp', 'N/A')}<br>
        """

        if 'altitude' in drone:
            popup_html += f"<b>Altitude:</b> {drone['altitude']} m<br>"
        if 'speed' in drone:
            popup_html += f"<b>Speed:</b> {drone['speed']} m/s<br>"

        # Create marker (larger if current position)
        icon_color = 'darkred' if is_current else MapGenerator.DRONE_COLOR
        folium.Marker(
            location=[lat, lon],
            popup=folium.Popup(popup_html, max_width=250),
            tooltip=f"Drone {drone.get('drone_id', 'N/A')} {'(NOW)' if is_current else ''}",
            icon=folium.Icon(color=icon_color, icon='plane', prefix='fa')
        ).add_to(map_obj)

    @staticmethod
    def _add_pin_marker(map_obj, pin):
        """Add a manual pin marker to the map"""
        lat = pin.get('lat')
        lon = pin.get('lon')

        if lat is None or lon is None:
            return

        # Create popup content
        popup_html = f"""
        <b>{pin.get('label', 'Manual Pin')}</b><br>
        <b>Lat:</b> {lat:.6f}<br>
        <b>Lon:</b> {lon:.6f}<br>
        """

        if 'description' in pin:
            popup_html += f"<b>Note:</b> {pin['description']}<br>"

        # Create marker
        folium.Marker(
            location=[lat, lon],
            popup=folium.Popup(popup_html, max_width=250),
            tooltip=pin.get('label', 'Pin'),
            icon=folium.Icon(color=MapGenerator.PIN_COLOR, icon='info-sign')
        ).add_to(map_obj)


# =============================================================================
# STANDALONE TEST
# =============================================================================

if __name__ == "__main__":
    # Test data
    test_vessels = [
        {'lat': 40.5, 'lon': 14.5, 'mmsi': '123456789', 'timestamp': '2024-01-15 10:30:00', 'speed': 12.5, 'course': 180},
        {'lat': 40.7, 'lon': 14.8, 'mmsi': '987654321', 'timestamp': '2024-01-15 10:31:00', 'speed': 8.2, 'course': 90},
    ]

    test_drones = [
        {'lat': 40.6, 'lon': 14.6, 'drone_id': 'DRONE_01', 'timestamp': '2024-01-15 10:30:00', 'altitude': 100, 'speed': 15},
    ]

    test_pins = [
        {'lat': 40.55, 'lon': 14.55, 'label': 'Test Location', 'description': 'This is a test pin'},
    ]

    # Generate map
    html = MapGenerator.generate(
        vessel_data=test_vessels,
        drone_data=test_drones,
        pins=test_pins
    )

    # Save to file
    with open('test_map.html', 'w', encoding='utf-8') as f:
        f.write(html)

    print("Test map generated: test_map.html")
