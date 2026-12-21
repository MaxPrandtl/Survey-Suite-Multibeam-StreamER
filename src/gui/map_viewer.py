"""
Map Viewer Widget
QWebEngineView with QWebChannel for incremental map updates
"""

from PySide6.QtWidgets import QWidget, QVBoxLayout
from PySide6.QtCore import Signal, QUrl
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebChannel import QWebChannel


class MapViewer(QWidget):
    """
    Widget for displaying interactive Leaflet maps with incremental updates.
    Uses QWebChannel to communicate with JavaScript without full page reload.

    Signals:
        mapClicked: Emitted when user clicks on map (lat, lon)
        mapRightClicked: Emitted when user right-clicks on map (lat, lon) - add pin
        mapRefreshRequested: Emitted when user requests map refresh from context menu
        pinEditRequested: Emitted when user wants to edit a pin (pin_id)
        pinDeleteRequested: Emitted when user wants to delete a pin (pin_id)
        pinDragEnd: Emitted when user finishes dragging a pin (pin_id, new_lat, new_lon)
    """

    mapClicked = Signal(float, float)  # lat, lon
    mapReady = Signal()  # Emitted when map is fully loaded
    mapRightClicked = Signal(float, float)  # lat, lon - for manual pin placement
    mapRefreshRequested = Signal()  # context menu refresh
    pinEditRequested = Signal(str)  # pin_id
    pinDeleteRequested = Signal(str)  # pin_id
    pinDragEnd = Signal(str, float, float)  # pin_id, new_lat, new_lon

    def __init__(self, settings_manager=None, parent=None):
        """
        Initialize map viewer

        Args:
            settings_manager: SettingsManager instance for reading configuration
            parent: Parent widget
        """
        super().__init__(parent)

        # Store settings manager
        self.settings_manager = settings_manager

        # Map bridge for Python-JS communication
        self.bridge = None
        self.channel = None

        # Mission settings (static target information)
        self.mission_settings = None
        self.vessel_configs = {}  # Dictionary: {vessel_id: config}
        self.drone_configs = {}   # Dictionary: {drone_id: config}

        # Full position history — unbounded, delta-sent to JS
        self._vessel_history = []
        self._drone_history  = []
        self._vessel_sent_idx = 0   # how many vessel points JS has already received
        self._drone_sent_idx  = 0   # same for drone

        # Setup UI
        self._setup_ui()

        # Load Leaflet map template
        self._load_leaflet_map()

        print("[MapViewer] Initialized with QWebChannel")

    def _setup_ui(self):
        """Setup the UI layout"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Create QWebEngineView
        self.webview = QWebEngineView()
        self.webview.setMinimumSize(400, 400)

        layout.addWidget(self.webview)

    def _load_leaflet_map(self):
        """Load the Leaflet map template with QWebChannel"""
        from src.map.leaflet_map_template import LeafletMapTemplate
        from src.map.map_bridge import MapBridge

        # Create bridge
        self.bridge = MapBridge()

        # Setup QWebChannel
        self.channel = QWebChannel()
        self.channel.registerObject("bridge", self.bridge)

        # Set channel to webview page
        self.webview.page().setWebChannel(self.channel)

        # Load HTML template
        html = LeafletMapTemplate.generate_html()
        self.webview.setHtml(html)

        # Connect bridge signals
        self.bridge.mapReady.connect(self._on_map_ready)
        self.bridge.mapRightClicked.connect(self._on_map_right_click)
        self.bridge.mapRefreshRequested.connect(self._on_map_refresh_requested)
        self.bridge.pinEditRequested.connect(self._on_pin_edit_requested)
        self.bridge.pinDeleteRequested.connect(self._on_pin_delete_requested)
        self.bridge.pinDragEnd.connect(self._on_pin_drag_end)
        self.bridge.vesselTrailClearRequested.connect(self.clear_vessel_trail)
        self.bridge.droneTrailClearRequested.connect(self.clear_drone_trail)

        print("[MapViewer] Leaflet map loaded with QWebChannel bridge")

    def _on_map_ready(self):
        """Handle map ready signal from JavaScript. Resend full history on reload."""
        print("[MapViewer] Map is ready")
        # Reset sent indexes so the full history is pushed in one 'full' message
        self._vessel_sent_idx = 0
        self._drone_sent_idx  = 0
        if self._vessel_history:
            pts = self._prepare_vessel_data(self._vessel_history)
            self.bridge.update_vessel_data(pts, mode='full')
            self._vessel_sent_idx = len(self._vessel_history)
        if self._drone_history:
            pts = self._prepare_drone_data(self._drone_history)
            self.bridge.update_drone_data(pts, mode='full')
            self._drone_sent_idx = len(self._drone_history)
        self.mapReady.emit()

    def _on_map_right_click(self, lat: float, lon: float):
        """
        Handle right-click event from JavaScript (Add Pin).
        Re-emits as mapRightClicked signal for parent to handle.
        """
        print(f"[MapViewer] Right-click received at {lat:.6f}, {lon:.6f}")
        self.mapRightClicked.emit(lat, lon)

    def _on_map_refresh_requested(self):
        """Handle map refresh request from context menu."""
        print("[MapViewer] Refresh requested")
        self.mapRefreshRequested.emit()

    def _on_pin_edit_requested(self, pin_id: str):
        """Handle pin edit request from context menu."""
        print(f"[MapViewer] Pin edit requested: {pin_id}")
        self.pinEditRequested.emit(pin_id)

    def _on_pin_delete_requested(self, pin_id: str):
        """Handle pin delete request from context menu."""
        print(f"[MapViewer] Pin delete requested: {pin_id}")
        self.pinDeleteRequested.emit(pin_id)

    def _on_pin_drag_end(self, pin_id: str, lat: float, lon: float):
        """Handle pin drag end event."""
        print(f"[MapViewer] Pin drag end: {pin_id} -> {lat:.6f}, {lon:.6f}")
        self.pinDragEnd.emit(pin_id, lat, lon)

    def clear_vessel_trail(self):
        """Wipe vessel trail history and tell JS to clear the polyline."""
        self._vessel_history.clear()
        self._vessel_sent_idx = 0
        if self.bridge:
            self.bridge.update_vessel_data([], mode='clear')
        print("[MapViewer] Vessel trail cleared")

    def clear_drone_trail(self):
        """Wipe drone trail history and tell JS to clear the polyline."""
        self._drone_history.clear()
        self._drone_sent_idx = 0
        if self.bridge:
            self.bridge.update_drone_data([], mode='clear')
        print("[MapViewer] Drone trail cleared")

    def set_mission_settings(self, mission_settings):
        """
        Set mission settings (called once at the beginning).
        Stores static target information (vessel dimensions, colors, etc.).

        Args:
            mission_settings: Dictionary containing vessel and drone configurations
        """
        self.mission_settings = mission_settings

        # Build lookup dictionaries for quick access
        for vessel in mission_settings.get('vessels', []):
            self.vessel_configs[vessel['id']] = vessel

        for drone in mission_settings.get('drones', []):
            self.drone_configs[drone['id']] = drone

        print(f"[MapViewer] Mission settings loaded: {len(self.vessel_configs)} vessels, {len(self.drone_configs)} drones")

        # Debug: print vessel configs
        for vessel_id, config in self.vessel_configs.items():
            print(f"[MapViewer] Vessel {vessel_id}: length={config.get('length')}, width={config.get('width')}, color={config.get('color')}")

    def update_map(self, vessel_data=None, drone_data=None, pins=None):
        """
        Update map with new data incrementally (without full reload).
        Accumulates data on client side for trajectory display.

        Args:
            vessel_data: List of NEW vessel positions (incremental)
            drone_data: List of NEW drone positions (incremental)
            pins: List of manual pins
        """
        vessel_data = vessel_data or []
        drone_data = drone_data or []
        pins = pins or []

        if not self.bridge:
            print("[MapViewer] Warning: Bridge not initialized yet")
            return

        try:
            # Vessel: append new points, send only the delta to JS
            if vessel_data:
                self._vessel_history.extend(vessel_data)
                delta = self._vessel_history[self._vessel_sent_idx:]
                if delta:
                    pts = self._prepare_vessel_data(delta)
                    self.bridge.update_vessel_data(pts, mode='delta')
                    self._vessel_sent_idx = len(self._vessel_history)

            # Drone: same delta pattern
            if drone_data:
                self._drone_history.extend(drone_data)
                delta = self._drone_history[self._drone_sent_idx:]
                if delta:
                    pts = self._prepare_drone_data(delta)
                    self.bridge.update_drone_data(pts, mode='delta')
                    self._drone_sent_idx = len(self._drone_history)

            if pins:
                pins_json = self._prepare_pins_data(pins)
                self.bridge.update_pins(pins_json)

        except Exception as e:
            print(f"[MapViewer] Error updating map: {e}")
            import traceback
            traceback.print_exc()

    def _prepare_vessel_data(self, vessel_data):
        """
        Prepare vessel data for JSON serialization.

        Args:
            vessel_data: List of dicts with vessel position data

        Returns:
            List of dicts ready for JSON serialization
        """
        prepared = []
        for v in vessel_data:
            lat = v.get('lat')
            lon = v.get('lon')

            # Skip invalid positions
            if lat is None or lon is None:
                continue

            item = {
                'lat': float(lat),
                'lon': float(lon),
                'mmsi': str(v.get('mmsi', v.get('target_id', 'N/A'))),
                'timestamp': str(v.get('timestamp', 'N/A'))
            }

            # Add target_id for dimension lookup
            target_id = v.get('target_id')
            if target_id is not None:
                item['target_id'] = int(target_id)

                # Enrich with mission settings if available
                if target_id in self.vessel_configs:
                    config = self.vessel_configs[target_id]
                    item['length'] = config.get('length')
                    item['width'] = config.get('width')
                    item['color'] = config.get('color')
                    item['crp'] = config.get('crp', {'x': 0, 'y': 0, 'z': 0})  # Center Reference Point
                    item['devices'] = config.get('devices', [])  # List of devices with positions

            # Add altitude if available
            alt = v.get('alt')
            if alt is not None:
                item['alt'] = float(alt)

            # Add heading if available
            heading = v.get('heading')
            if heading is not None:
                item['heading'] = float(heading)

            prepared.append(item)

        return prepared

    def _prepare_drone_data(self, drone_data):
        """
        Prepare drone data for JSON serialization.

        Args:
            drone_data: List of dicts with drone position data

        Returns:
            List of dicts ready for JSON serialization
        """
        prepared = []
        for d in drone_data:
            lat = d.get('lat')
            lon = d.get('lon')

            # Skip invalid positions
            if lat is None or lon is None:
                continue

            item = {
                'lat': float(lat),
                'lon': float(lon),
                'drone_id': str(d.get('drone_id', d.get('target_id', 'N/A'))),
                'timestamp': str(d.get('timestamp', 'N/A'))
            }

            # Add target_id and enrich with mission settings
            target_id = d.get('target_id')
            if target_id is not None:
                item['target_id'] = int(target_id)

                # Enrich with mission settings if available
                if target_id in self.drone_configs:
                    config = self.drone_configs[target_id]
                    item['color'] = config.get('color')

            # Add depth if available
            depth = d.get('depth')
            if depth is not None:
                item['depth'] = float(depth)

            prepared.append(item)

        return prepared

    def _prepare_pins_data(self, pins):
        """
        Prepare pins data for JSON serialization.

        Args:
            pins: List of dicts with pin data (new format with style)

        Returns:
            List of dicts ready for JSON serialization
        """
        print(f"[MapViewer] _prepare_pins_data called with {len(pins) if pins else 0} pins")
        prepared = []
        for p in pins:
            lat = p.get('lat')
            lon = p.get('lon')

            print(f"[MapViewer] Processing pin: id={p.get('id')}, lat={lat}, lon={lon}")

            # Skip invalid positions
            if lat is None or lon is None:
                print(f"[MapViewer] Skipping pin with invalid position: lat={lat}, lon={lon}")
                continue

            item = {
                'id': p.get('id', ''),
                'lat': float(lat),
                'lon': float(lon),
                'title': str(p.get('title', p.get('label', 'Pin'))),
                'timestamp': str(p.get('timestamp', '')),
                'notes': str(p.get('notes', p.get('description', ''))),
                'depth': p.get('depth'),
                'style': p.get('style', {
                    'color': p.get('color', 'red'),
                    'icon': 'map-marker',
                    'labelVisible': False
                })
            }

            prepared.append(item)

        return prepared

    def update_pins(self, pins):
        """
        Update only pins on the map.

        Args:
            pins: List of pin dicts with new format (id, title, lat, lon, notes, depth, style)
        """
        print(f"[MapViewer] update_pins called with {len(pins) if pins else 0} pins")

        if not self.bridge:
            print("[MapViewer] Warning: Bridge not initialized yet")
            return

        try:
            pins_json = self._prepare_pins_data(pins)
            print(f"[MapViewer] Prepared {len(pins_json)} pins for bridge")
            self.bridge.update_pins(pins_json)
        except Exception as e:
            print(f"[MapViewer] Error updating pins: {e}")
            import traceback
            traceback.print_exc()

    def update_gis_layer(self, layer_id: str, name: str, geojson_str: str):
        """
        Add or replace a GIS vector layer (polylines/polygons) on the map.

        Args:
            layer_id: Unique identifier for the layer
            name: Display name for the layer
            geojson_str: GeoJSON FeatureCollection as a string
        """
        if not self.bridge:
            print("[MapViewer] Warning: Bridge not initialized yet")
            return
        try:
            self.bridge.update_gis_layer(layer_id, name, geojson_str)
        except Exception as e:
            print(f"[MapViewer] Error updating GIS layer: {e}")

    def remove_gis_layer(self, layer_id: str):
        """Remove a GIS vector layer from the map."""
        if not self.bridge:
            return
        try:
            self.bridge.remove_gis_layer(layer_id)
        except Exception as e:
            print(f"[MapViewer] Error removing GIS layer: {e}")

    def center_on_location(self, lat: float, lon: float, zoom: int = 15):
        """
        Center the map on a specific location.

        Args:
            lat: Latitude
            lon: Longitude
            zoom: Zoom level (default 15)
        """
        if self.bridge:
            self.bridge.center_map(lat, lon, zoom)
            print(f"[MapViewer] Centering on {lat:.6f}, {lon:.6f}")

    def clear(self):
        """Clear the map data and reset accumulated data"""
        print("[MapViewer] Clearing map")

        # Reset accumulated data
        self.accumulated_vessel_data = []
        self.accumulated_drone_data = []

        # Clear map display
        if self.bridge:
            self.bridge.update_vessel_data([])
            self.bridge.update_drone_data([])
            self.bridge.update_pins([])

    def center_on_vessel(self):
        """Center map on vessel position"""
        if self.bridge:
            self.bridge.center_on_vessel()

    def center_on_drone(self):
        """Center map on drone position"""
        if self.bridge:
            self.bridge.center_on_drone()

    def fit_all_data(self):
        """Fit map to show all data"""
        if self.bridge:
            self.bridge.fit_all_data()

    def set_custom_tile_layer(self, url: str, options: dict = None):
        """
        Set a custom tile layer as map background.

        Args:
            url: Tile URL pattern (e.g., 'http://localhost:8000/tiles/{z}/{x}/{y}.png')
            options: Dictionary of Leaflet tile layer options:
                - maxZoom: Maximum zoom level (default: 19)
                - minZoom: Minimum zoom level (default: 0)
                - attribution: Attribution text
                - tms: True if tiles use TMS coordinate system
                - opacity: Layer opacity (0-1)

        Example:
            viewer.set_custom_tile_layer(
                'http://localhost:8000/tiles/{z}/{x}/{y}.png',
                {'maxZoom': 18, 'attribution': 'Custom Map'}
            )
        """
        if self.bridge:
            self.bridge.set_custom_tile_layer(url, options or {})
            print(f"[MapViewer] Setting custom tile layer: {url}")

    def reset_to_osm(self):
        """Reset map to OpenStreetMap base layer"""
        if self.bridge:
            self.bridge.reset_to_osm()
            print("[MapViewer] Resetting to OSM")

    def set_orthomosaic(self, url: str, bounds: dict = None, opacity: float = 0.8):
        """
        Set orthomosaic overlay on the map.

        Args:
            url: Tile URL pattern for the orthomosaic
            bounds: Optional dict with {west, south, east, north} to fit map
            opacity: Layer opacity (0-1), default 0.8
        """
        if self.bridge:
            self.bridge.set_orthomosaic(url, bounds, opacity)
            print(f"[MapViewer] Setting orthomosaic: {url}")

    def remove_orthomosaic(self):
        """Remove orthomosaic overlay from the map."""
        if self.bridge:
            self.bridge.remove_orthomosaic()
            print("[MapViewer] Removing orthomosaic")

    def set_orthomosaic_opacity(self, opacity: float):
        """
        Set orthomosaic layer opacity.

        Args:
            opacity: Opacity value (0-1)
        """
        if self.bridge:
            self.bridge.set_orthomosaic_opacity(opacity)
            print(f"[MapViewer] Setting orthomosaic opacity: {opacity}")

    # ── Multi-layer orthomosaics ────────────────────────────────────────────
    def add_ortho_layer(self, layer_id: int, url: str, bounds: dict = None,
                        opacity: float = 0.8, fit: bool = True):
        """Add/replace an orthomosaic layer identified by layer_id."""
        if self.bridge:
            self.bridge.add_ortho_layer(layer_id, url, bounds, opacity, fit)

    def remove_ortho_layer(self, layer_id: int):
        """Remove the orthomosaic layer identified by layer_id."""
        if self.bridge:
            self.bridge.remove_ortho_layer(layer_id)

    def set_ortho_layer_opacity(self, layer_id: int, opacity: float):
        if self.bridge:
            self.bridge.set_ortho_layer_opacity(layer_id, opacity)

    def set_ortho_layer_visibility(self, layer_id: int, visible: bool):
        if self.bridge:
            self.bridge.set_ortho_layer_visibility(layer_id, visible)

    def set_dtm(self, data_uri: str, bounds: list):
        """Update the live DTM overlay on the map."""
        if self.bridge:
            self.bridge.set_dtm(data_uri, bounds)

    def remove_dtm(self):
        """Remove the live DTM overlay from the map."""
        if self.bridge:
            self.bridge.remove_dtm()

    def set_colorbar(self, vmin: float, vmax: float, gradient: str = ""):
        """Show depth colorbar legend with the given value range."""
        if self.bridge:
            self.bridge.set_colorbar(vmin, vmax, gradient)

    def remove_colorbar(self):
        """Hide the depth colorbar legend."""
        if self.bridge:
            self.bridge.remove_colorbar()

    def set_drone_heading(self, heading: float):
        """
        Update drone marker heading/orientation.

        Args:
            heading: Heading in degrees (0=North, 90=East)
        """
        if self.bridge:
            self.bridge.set_drone_heading(heading)

    def set_drone_trail_style(self, style: str):
        """
        Set drone trail visualization style.

        Args:
            style: 'line' (polyline only), 'points' (circles only), or 'both'
        """
        if self.bridge:
            self.bridge.set_drone_trail_style(style)
            print(f"[MapViewer] Setting drone trail style: {style}")

    def set_trail_options(self, options: dict):
        """
        Set trail appearance options (color, weight, opacity, point radius).

        Args:
            options: dict with 'drone' and/or 'vessel' sub-dicts
        """
        if self.bridge:
            self.bridge.set_trail_options(options)
