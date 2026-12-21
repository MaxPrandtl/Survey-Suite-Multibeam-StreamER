"""
Map Bridge for Python-JavaScript Communication
Uses QWebChannel to send data updates to Leaflet map
"""

from PySide6.QtCore import QObject, Signal, Slot
import json


class MapBridge(QObject):
    """
    Bridge between Python and JavaScript using QWebChannel.
    Exposes methods that can be called from JavaScript and
    provides signals to update the map from Python.
    """

    # Signals to send data to JavaScript
    vesselDataChanged = Signal(str)  # JSON string {mode, points}
    droneDataChanged = Signal(str)   # JSON string {mode, points}
    pinsChanged = Signal(str)        # JSON string of pins data
    customTileLayerChanged = Signal(str, str)  # URL, JSON options string
    centerMapRequested = Signal(float, float, int)  # lat, lon, zoom
    orthomosaicChanged = Signal(str, str, float)  # URL, bounds JSON, opacity (legacy single)
    orthomosaicOpacityChanged = Signal(float)  # opacity value (legacy single)
    # Multi-layer orthomosaics — each keyed by an integer layer id.
    orthoLayerChanged = Signal(int, str, str, float, bool)  # id, URL, bounds JSON, opacity, fit
    orthoLayerRemoved = Signal(int)                         # id
    orthoLayerOpacityChanged = Signal(int, float)           # id, opacity
    orthoLayerVisibilityChanged = Signal(int, bool)         # id, visible
    droneTrailStyleChanged = Signal(str)   # 'line', 'points', or 'both'
    trailOptionsChanged = Signal(str)      # JSON {drone:{color,lineWeight,pointRadius,opacity}, vessel:{...}}
    droneHeadingChanged = Signal(float)   # heading in degrees (0-360)
    gisLayerChanged = Signal(str)    # JSON string with GIS layer data
    gisLayerRemoved = Signal(str)    # layer_id to remove
    colorbarsChanged = Signal(str)   # JSON {vmin, vmax} or "" to remove
    dtmChanged = Signal(str, str)  # data_uri (or ""), bounds_json
    vesselTrailClearRequested = Signal()  # JS → Python: clear vessel trail
    droneTrailClearRequested = Signal()   # JS → Python: clear drone trail

    # Signals received from JavaScript (map interactions)
    mapReady = Signal()  # Emitted when map is fully loaded and ready
    mapRightClicked = Signal(float, float)  # lat, lon - context menu "Add Pin"
    mapRefreshRequested = Signal()  # context menu "Refresh Map"
    pinEditRequested = Signal(str)  # pin_id - context menu "Edit" on pin
    pinDeleteRequested = Signal(str)  # pin_id - context menu "Delete" on pin
    pinDragEnd = Signal(str, float, float)  # pin_id, new_lat, new_lon - drag & drop

    def __init__(self, parent=None):
        super().__init__(parent)
        print("[MapBridge] Initialized")

    def update_vessel_data(self, vessel_data: list, mode: str = 'delta'):
        """
        Update vessel trail on the map.
        mode: 'delta' (add new points), 'full' (full rebuild on reload), 'clear'
        """
        payload = json.dumps({"mode": mode, "points": vessel_data})
        self.vesselDataChanged.emit(payload)

    def update_drone_data(self, drone_data: list, mode: str = 'delta'):
        """
        Update drone trail on the map.
        mode: 'delta' (add new points), 'full' (full rebuild on reload), 'clear'
        """
        payload = json.dumps({"mode": mode, "points": drone_data})
        self.droneDataChanged.emit(payload)

    @Slot()
    def clear_vessel_trail(self):
        """Called from JS clear button — notifies Python to wipe vessel history."""
        self.vesselTrailClearRequested.emit()

    @Slot()
    def clear_drone_trail(self):
        """Called from JS clear button — notifies Python to wipe drone history."""
        self.droneTrailClearRequested.emit()

    @Slot(list)
    def update_pins(self, pins):
        """
        Update manual pins on the map.

        Args:
            pins: List of dicts with pin data
        """
        # Convert to JSON and emit signal
        json_data = json.dumps(pins)
        self.pinsChanged.emit(json_data)
        print(f"[MapBridge] Pins updated: {len(pins)} pins")

    @Slot()
    def center_on_vessel(self):
        """Request to center map on vessel (called from JavaScript)"""
        print("[MapBridge] Center on vessel requested")

    @Slot()
    def center_on_drone(self):
        """Request to center map on drone (called from JavaScript)"""
        print("[MapBridge] Center on drone requested")

    @Slot()
    def fit_all_data(self):
        """Request to fit map to all data (called from JavaScript)"""
        print("[MapBridge] Fit all data requested")

    @Slot(str)
    def log_from_js(self, message):
        """Receive log messages from JavaScript"""
        print(f"[MapBridge][JS] {message}")
        # Check if this is the "ready" message and emit signal
        if "ready" in message.lower():
            self.mapReady.emit()

    @Slot(str, dict)
    def set_custom_tile_layer(self, url, options=None):
        """
        Set a custom tile layer on the map.

        Args:
            url: Tile URL pattern (e.g., 'http://localhost:8000/tiles/{z}/{x}/{y}.png')
            options: Dictionary of Leaflet tile layer options (maxZoom, attribution, etc.)
        """
        options = options or {}
        options_json = json.dumps(options)
        self.customTileLayerChanged.emit(url, options_json)
        print(f"[MapBridge] Custom tile layer set: {url}")

    @Slot()
    def reset_to_osm(self):
        """Reset map to OpenStreetMap base layer"""
        # Emit empty URL to trigger reset
        self.customTileLayerChanged.emit("", "{}")
        print("[MapBridge] Reset to OSM layer")

    @Slot(float, float)
    def on_map_right_click(self, lat: float, lon: float):
        """
        Handle right-click event from JavaScript.
        Called when user right-clicks on the map.

        Args:
            lat: Latitude of click location
            lon: Longitude of click location
        """
        print(f"[MapBridge] Right-click at {lat:.6f}, {lon:.6f}")
        self.mapRightClicked.emit(lat, lon)

    @Slot(float, float, int)
    def center_map(self, lat: float, lon: float, zoom: int = 15):
        """
        Center the map on a specific location.

        Args:
            lat: Latitude
            lon: Longitude
            zoom: Zoom level (default 15)
        """
        self.centerMapRequested.emit(lat, lon, zoom)
        print(f"[MapBridge] Center map at {lat:.6f}, {lon:.6f} (zoom {zoom})")

    @Slot()
    def on_map_refresh_requested(self):
        """
        Handle refresh map request from JavaScript context menu.
        """
        print("[MapBridge] Map refresh requested")
        self.mapRefreshRequested.emit()

    @Slot(str)
    def on_pin_edit_requested(self, pin_id: str):
        """
        Handle pin edit request from JavaScript context menu.

        Args:
            pin_id: ID of the pin to edit
        """
        print(f"[MapBridge] Pin edit requested: {pin_id}")
        self.pinEditRequested.emit(pin_id)

    @Slot(str)
    def on_pin_delete_requested(self, pin_id: str):
        """
        Handle pin delete request from JavaScript context menu.

        Args:
            pin_id: ID of the pin to delete
        """
        print(f"[MapBridge] Pin delete requested: {pin_id}")
        self.pinDeleteRequested.emit(pin_id)

    @Slot(str, float, float)
    def on_pin_drag_end(self, pin_id: str, lat: float, lon: float):
        """
        Handle pin drag end event from JavaScript.

        Args:
            pin_id: ID of the pin that was dragged
            lat: New latitude
            lon: New longitude
        """
        print(f"[MapBridge] Pin drag end: {pin_id} -> {lat:.6f}, {lon:.6f}")
        self.pinDragEnd.emit(pin_id, lat, lon)

    def set_orthomosaic(self, url: str, bounds: dict = None, opacity: float = 0.8):
        """
        Set orthomosaic overlay on the map.

        Args:
            url: Tile URL pattern (e.g., 'http://localhost:8765/tiles/{z}/{x}/{y}.png')
            bounds: Optional dict with {west, south, east, north} to fit map
            opacity: Layer opacity (0-1), default 0.8
        """
        bounds_json = json.dumps(bounds) if bounds else ""
        self.orthomosaicChanged.emit(url, bounds_json, opacity)
        print(f"[MapBridge] Orthomosaic set: {url}, opacity={opacity}")

    def remove_orthomosaic(self):
        """Remove orthomosaic overlay from the map."""
        self.orthomosaicChanged.emit("", "", 0)
        print("[MapBridge] Orthomosaic removed")

    def set_orthomosaic_opacity(self, opacity: float):
        """
        Set orthomosaic layer opacity.

        Args:
            opacity: Opacity value (0-1)
        """
        self.orthomosaicOpacityChanged.emit(opacity)
        print(f"[MapBridge] Orthomosaic opacity set to {opacity}")

    # ── Multi-layer orthomosaics ────────────────────────────────────────────
    def add_ortho_layer(self, layer_id: int, url: str, bounds: dict = None,
                        opacity: float = 0.8, fit: bool = True):
        """Add or replace an orthomosaic layer identified by layer_id."""
        bounds_json = json.dumps(bounds) if bounds else ""
        self.orthoLayerChanged.emit(int(layer_id), url, bounds_json, float(opacity), bool(fit))
        print(f"[MapBridge] Ortho layer {layer_id} set: {url} opacity={opacity} fit={fit}")

    def remove_ortho_layer(self, layer_id: int):
        """Remove the orthomosaic layer identified by layer_id."""
        self.orthoLayerRemoved.emit(int(layer_id))
        print(f"[MapBridge] Ortho layer {layer_id} removed")

    def set_ortho_layer_opacity(self, layer_id: int, opacity: float):
        """Set opacity of a single orthomosaic layer."""
        self.orthoLayerOpacityChanged.emit(int(layer_id), float(opacity))

    def set_ortho_layer_visibility(self, layer_id: int, visible: bool):
        """Show/hide a single orthomosaic layer without discarding it."""
        self.orthoLayerVisibilityChanged.emit(int(layer_id), bool(visible))

    def set_colorbar(self, vmin: float, vmax: float, gradient: str = ""):
        """Show depth colorbar legend with the given value range.

        gradient: optional CSS linear-gradient string matching the active colormap.
                  If empty, JS falls back to the hardcoded jet_r gradient.
        """
        self.colorbarsChanged.emit(json.dumps({"vmin": vmin, "vmax": vmax, "gradient": gradient}))
        print(f"[MapBridge] Colorbar set: vmin={vmin:.3f}, vmax={vmax:.3f}")

    def remove_colorbar(self):
        """Hide the depth colorbar legend."""
        self.colorbarsChanged.emit("")
        print("[MapBridge] Colorbar removed")

    def set_drone_heading(self, heading: float):
        """
        Update drone marker heading/orientation.

        Args:
            heading: Heading in degrees (0=North, 90=East, 180=South, 270=West)
        """
        self.droneHeadingChanged.emit(heading)

    def update_gis_layer(self, layer_id: str, name: str, geojson_str: str):
        """
        Add or replace a GIS vector layer on the map.

        Args:
            layer_id: Unique identifier for the layer (used to replace existing)
            name: Display name for the layer
            geojson_str: GeoJSON FeatureCollection as a string
        """
        layer_data = {
            "id": layer_id,
            "name": name,
            "visible": True,
            "style": {"color": "#000000", "weight": 1.5, "opacity": 0.85},
            "geojson": json.loads(geojson_str)
        }
        self.gisLayerChanged.emit(json.dumps(layer_data))
        print(f"[MapBridge] GIS layer updated: {layer_id}")

    def remove_gis_layer(self, layer_id: str):
        """Remove a GIS vector layer from the map."""
        self.gisLayerRemoved.emit(layer_id)
        print(f"[MapBridge] GIS layer removed: {layer_id}")

    def set_trail_options(self, options: dict):
        """
        Set trail appearance options for drone and vessel.

        Args:
            options: dict with 'drone' and/or 'vessel' sub-dicts, each with:
                     color (hex), lineWeight (int), pointRadius (int), opacity (float)
        """
        self.trailOptionsChanged.emit(json.dumps(options))
        print(f"[MapBridge] Trail options updated")

    def set_dtm(self, data_uri: str, bounds: list):
        """
        Update the live DTM overlay on the map.

        Args:
            data_uri: PNG base64 data URI
            bounds: [south, west, north, east]
        """
        bounds_json = json.dumps(bounds)
        self.dtmChanged.emit(data_uri, bounds_json)

    def remove_dtm(self):
        """Remove the live DTM overlay from the map."""
        self.dtmChanged.emit("", "")

    def set_drone_trail_style(self, style: str):
        """
        Set drone trail visualization style.

        Args:
            style: 'line' (polyline only), 'points' (circles only), or 'both'
        """
        if style not in ('line', 'points', 'both'):
            style = 'line'  # Default to line
        self.droneTrailStyleChanged.emit(style)
        print(f"[MapBridge] Drone trail style set to {style}")
