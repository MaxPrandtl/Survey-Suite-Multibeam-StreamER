"""
Leaflet Map Template Generator
Generates a static HTML template with dynamic JavaScript update functions
"""


class LeafletMapTemplate:
    """
    Generates an interactive Leaflet map with JavaScript functions
    for dynamic updates without full page reload.
    """

    @staticmethod
    def generate_html():
        """
        Generate the base Leaflet map HTML with JavaScript update functions.
        This is loaded ONCE and then updated via QWebChannel.
        Uses INCREMENTAL updates to preserve zoom/pan and avoid full reloads.

        Returns:
            str: Complete HTML with embedded JavaScript
        """
        return """
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SINAPS Map Viewer</title>

    <!-- Leaflet CSS -->
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />

    <!-- Leaflet.awesome-markers CSS -->
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/Leaflet.awesome-markers/2.0.2/leaflet.awesome-markers.css" />

    <!-- Font Awesome for icons -->
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" />

    <!-- Leaflet Measure Plugin CSS -->
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/leaflet-measure@3.1.0/dist/leaflet-measure.min.css" />

    <style>
        body {
            margin: 0;
            padding: 0;
        }
        #map {
            position: absolute;
            top: 0;
            bottom: 0;
            left: 0;
            right: 0;
        }
    </style>
</head>
<body>
    <div id="map"></div>

    <!-- Leaflet JS -->
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>

    <!-- Leaflet.awesome-markers JS -->
    <script src="https://cdnjs.cloudflare.com/ajax/libs/Leaflet.awesome-markers/2.0.2/leaflet.awesome-markers.min.js"></script>

    <!-- Leaflet Measure Plugin JS -->
    <script src="https://cdn.jsdelivr.net/npm/leaflet-measure@3.1.0/dist/leaflet-measure.min.js"></script>

    <!-- Qt WebChannel for Python-JavaScript communication -->
    <script src="qrc:///qtwebchannel/qwebchannel.js"></script>

    <script>
        // Initialize map with high maxZoom for detailed view (1-2m resolution)
        var map = L.map('map', {
            maxZoom: 23,  // Allow very close zoom
            zoomSnap: 0.25,  // Allow fractional zoom levels for smoother zooming
            zoomDelta: 0.5
        }).setView([41.9028, 12.4964], 10);  // Default: Rome

        // Base tile layers
        var osmLayer = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
            maxZoom: 23,  // Allow zoom up to level 23
            maxNativeZoom: 19  // Native tiles only go to 19, will scale beyond that
        }).addTo(map);

        var customTileLayer = null;  // For custom background maps
        var orthomosaicLayer = null;  // For GeoTIFF orthomosaic overlay (legacy single)
        var orthomosaicOpacity = 0.8;  // Default opacity for orthomosaic
        var orthoLayers = {};  // Multi-layer orthomosaics: id -> L.tileLayer
        var dtmLayer = null;  // Live bathymetric DTM overlay

        // Add measure control
        var measureControl = new L.Control.Measure({
            position: 'topleft',
            primaryLengthUnit: 'meters',
            secondaryLengthUnit: 'kilometers',
            primaryAreaUnit: 'sqmeters',
            secondaryAreaUnit: 'hectares'
        });
        measureControl.addTo(map);

        // Add scale control (distance scale in bottom right)
        L.control.scale({
            position: 'bottomright',
            metric: true,
            imperial: false,
            maxWidth: 200
        }).addTo(map);

        // Layer groups for vessel, drone, and pins
        var vesselLayer = L.layerGroup().addTo(map);
        var droneLayer = L.layerGroup().addTo(map);
        var pinsLayer = L.layerGroup().addTo(map);

        // Add layer control for toggling layers visibility
        var overlayMaps = {
            "Vessel": vesselLayer,
            "Drone": droneLayer,
            "Manual Pins": pinsLayer
        };
        L.control.layers(null, overlayMaps, {
            position: 'topright',
            collapsed: true
        }).addTo(map);

        // Polylines for trajectories
        var vesselPolyline = null;
        var dronePolyline = null;

        // GIS vector layers (polylines/polygons loaded from shapefiles)
        var gisLayers = {};

        /** Returns midpoint of a LineString/MultiLineString as [lat, lon] */
        function getLineMidpoint(geometry) {
            var coords = null;
            if (geometry.type === 'LineString') {
                coords = geometry.coordinates;
            } else if (geometry.type === 'MultiLineString' && geometry.coordinates.length > 0) {
                coords = geometry.coordinates.reduce(function(a, b) {
                    return a.length >= b.length ? a : b;
                });
            }
            if (!coords || coords.length === 0) return null;
            var mid = coords[Math.floor(coords.length / 2)];
            return [mid[1], mid[0]];  // GeoJSON [lon,lat] → Leaflet [lat,lon]
        }

        /**
         * Add or replace a GIS vector layer on the map.
         * Lines with value=0 are drawn red. Numeric labels appear at each line's midpoint.
         * @param {Object} layerData - {id, name, visible, style, geojson}
         */
        function updateGisLayer(layerData) {
            var id = layerData.id;
            // Remove existing geom + labels
            if (gisLayers[id]) {
                if (gisLayers[id].geom)   map.removeLayer(gisLayers[id].geom);
                if (gisLayers[id].labels) map.removeLayer(gisLayers[id].labels);
                delete gisLayers[id];
            }
            if (!layerData.geojson || !layerData.visible) return;
            var style = layerData.style || {};

            // Detect elevation field: prefer known names, skip pure ID fields
            var elevFieldNames = ['ELEV', 'elev', 'ELEVATION', 'elevation', 'Z', 'z',
                                  'HEIGHT', 'height', 'DEPTH', 'depth', 'CONTOUR', 'contour'];
            var skipFieldNames  = ['ID', 'id', 'FID', 'fid', 'OBJECTID', 'objectid', 'OID', 'oid'];
            var labelField = null;
            if (layerData.geojson.features.length > 0) {
                var fp = layerData.geojson.features[0].properties || {};
                // 1st pass: look for known elevation field names
                for (var ei = 0; ei < elevFieldNames.length; ei++) {
                    var ek = elevFieldNames[ei];
                    if (fp.hasOwnProperty(ek) && fp[ek] !== null && fp[ek] !== ''
                            && !isNaN(parseFloat(fp[ek]))) {
                        labelField = ek;
                        break;
                    }
                }
                // 2nd pass: first numeric field that is not an ID
                if (!labelField) {
                    for (var k in fp) {
                        if (skipFieldNames.indexOf(k) === -1
                                && fp[k] !== null && fp[k] !== ''
                                && !isNaN(parseFloat(fp[k]))) {
                            labelField = k;
                            break;
                        }
                    }
                }
            }

            // Draw lines using Canvas renderer (much faster than SVG for large datasets):
            //   ELEV = 0         → red,   solid,  weight 2.5  (zero/waterline)
            //   ELEV is integer  → black, solid,  weight 1.8  (index contour)
            //   ELEV is decimal  → grey,  dashed, weight 0.8  (intermediate contour)
            var geomLayer = L.geoJSON(layerData.geojson, {
                renderer: L.canvas({ padding: 0.5 }),
                style: function(feature) {
                    var val = labelField && feature.properties ? parseFloat(feature.properties[labelField]) : NaN;
                    var isZero    = (!isNaN(val) && val === 0);
                    var isInteger = (!isNaN(val) && val % 1 === 0);  // 1.0, 2.0, 3.0 ...
                    if (isZero) {
                        return { color: '#CC0000', weight: 2.5, opacity: 0.9, dashArray: null };
                    } else if (isInteger) {
                        return { color: style.color || '#222222', weight: 1.8, opacity: 0.85, dashArray: null };
                    } else {
                        return { color: '#666666', weight: 0.8, opacity: 0.7, dashArray: '4, 4' };
                    }
                }
            });
            geomLayer.addTo(map);

            // Labels: only shown when zoomed in enough (avoids thousands of DOM elements at low zoom)
            var LABEL_MIN_ZOOM = 15;
            var labelsGroup = L.layerGroup();
            if (labelField) {
                layerData.geojson.features.forEach(function(feature) {
                    var raw = feature.properties && feature.properties[labelField];
                    if (raw === null || raw === undefined || raw === '') return;
                    var num = parseFloat(raw);
                    if (isNaN(num)) return;
                    var midPt = getLineMidpoint(feature.geometry);
                    if (!midPt) return;
                    var isZero    = (num === 0);
                    var isInteger = (num % 1 === 0);
                    var labelStr  = isInteger ? num.toString() : num.toFixed(1);
                    var spanStyle = isZero
                        ? 'font-size:9px;font-weight:bold;color:#CC0000;background:rgba(255,255,255,0.7);'
                        : isInteger
                            ? 'font-size:9px;font-weight:bold;color:#222;background:rgba(255,255,255,0.65);'
                            : 'font-size:8px;font-weight:normal;color:#555;background:rgba(255,255,255,0.55);';
                    var marker = L.marker(midPt, {
                        icon: L.divIcon({
                            className: '',
                            html: '<span style="' + spanStyle
                                + 'padding:1px 2px;border-radius:2px;white-space:nowrap;">'
                                + labelStr + '</span>',
                            iconSize: null,
                            iconAnchor: [12, 6]
                        }),
                        interactive: false
                    });
                    labelsGroup.addLayer(marker);
                });
            }
            // Only add labels to map if already zoomed in enough
            if (map.getZoom() >= LABEL_MIN_ZOOM) {
                labelsGroup.addTo(map);
            }

            gisLayers[id] = { geom: geomLayer, labels: labelsGroup, labelMinZoom: LABEL_MIN_ZOOM };
            console.log('GIS layer added: ' + id + ' (' + layerData.geojson.features.length + ' features)'
                      + (labelField ? ', label field: ' + labelField : ''));
        }

        /**
         * Remove a GIS vector layer (lines + labels) from the map.
         * @param {string} layerId - Layer ID to remove
         */
        function removeGisLayer(layerId) {
            if (gisLayers[layerId]) {
                if (gisLayers[layerId].geom)   map.removeLayer(gisLayers[layerId].geom);
                if (gisLayers[layerId].labels) map.removeLayer(gisLayers[layerId].labels);
                delete gisLayers[layerId];
                console.log('GIS layer removed: ' + layerId);
            }
        }

        // Store markers by ID for INCREMENTAL updates
        var vesselMarkers = {};
        var droneMarkers = {};

        // Current marker references (for centering)
        var currentVesselMarker = null;
        var currentDroneMarker = null;

        // Store all positions for trajectory
        var vesselPositions = [];
        var dronePositions = [];

        // Drone trail style: 'line', 'points', 'both'
        var droneTrailStyle = 'line';

        // Trail appearance options (overridden by Python settings)
        var droneTrailOpts  = {color: '#cc0000', lineWeight: 2, pointRadius: 3, opacity: 0.8, markerColor: '#cc0000'};
        var vesselTrailOpts = {color: '#0066cc', lineWeight: 2, opacity: 0.7, markerColor: '#0066cc'};

        // Layer for drone trail points (circle markers)
        var droneTrailPointsLayer = L.layerGroup().addTo(map);

        // Track the last circle marker so we can downgrade it when a newer one arrives
        var lastDroneCircleMarker = null;

        // Vessel-to-drone arrow layer and state
        var vesselToDroneArrow = null;
        var lastVesselPosition = null;
        var lastDronePosition = null;
        var arrowAnimationTimer = null;

        // Auto-fit flag (disabled after user interaction)
        var autoFit = true;

        // Disable auto-fit when user interacts with map
        map.on('zoomstart', function() { autoFit = false; });
        map.on('movestart', function() { autoFit = false; });

        /**
         * Set custom tile layer from URL
         * @param {string} url - Tile URL pattern with {z}/{x}/{y}
         * @param {object} options - Leaflet tile layer options
         */
        function setCustomTileLayer(url, options) {
            console.log('Setting custom tile layer:', url);

            // Remove existing custom layer
            if (customTileLayer) {
                map.removeLayer(customTileLayer);
            }

            // Create and add new custom layer
            customTileLayer = L.tileLayer(url, options || {
                maxZoom: 19,
                attribution: 'Custom Map'
            });

            // Replace OSM with custom
            map.removeLayer(osmLayer);
            customTileLayer.addTo(map);
        }

        /**
         * Reset to OpenStreetMap
         */
        function resetToOSM() {
            console.log('Resetting to OSM layer');
            if (customTileLayer) {
                map.removeLayer(customTileLayer);
                customTileLayer = null;
            }
            osmLayer.addTo(map);
        }

        /**
         * Set orthomosaic overlay from tile server URL
         * @param {string} url - Tile URL pattern with {z}/{x}/{y}
         * @param {object} bounds - Optional bounds {west, south, east, north} to fit map
         * @param {number} opacity - Layer opacity (0-1), default 0.8
         */
        function setOrthomosaicLayer(url, bounds, opacity) {
            console.log('Setting orthomosaic layer:', url);

            // Remove existing orthomosaic layer
            if (orthomosaicLayer) {
                map.removeLayer(orthomosaicLayer);
                orthomosaicLayer = null;
            }

            if (!url) {
                console.log('Orthomosaic layer removed');
                return;
            }

            // Set opacity
            orthomosaicOpacity = (opacity !== undefined) ? opacity : 0.8;

            // Get maxNativeZoom from bounds if provided (calculated from GeoTIFF resolution)
            var maxNativeZoom = (bounds && bounds.max_native_zoom) ? bounds.max_native_zoom : 15;

            console.log('Creating orthomosaic layer with maxNativeZoom:', maxNativeZoom);

            // Create orthomosaic tile layer
            orthomosaicLayer = L.tileLayer(url, {
                maxZoom: 23,           // Allow zooming to street/meter level
                maxNativeZoom: maxNativeZoom,  // Native tiles up to this zoom
                opacity: orthomosaicOpacity,
                attribution: 'Orthomosaic',
                errorTileUrl: '',      // Don't show error tiles
                tileSize: 256,
                crossOrigin: true,
                keepBuffer: 4          // Keep more tiles in buffer when panning
            });

            // Add layer BELOW vessel/drone/pins but ABOVE OSM
            orthomosaicLayer.addTo(map);

            // Ensure layer order: OSM < Orthomosaic < Vessel/Drone/Pins
            orthomosaicLayer.bringToBack();
            osmLayer.bringToBack();

            // Fit to bounds if provided
            if (bounds && bounds.west !== undefined) {
                var leafletBounds = L.latLngBounds(
                    [bounds.south, bounds.west],
                    [bounds.north, bounds.east]
                );
                // Fit to full extent, allow up to native zoom + 2
                var fitMaxZoom = Math.min(maxNativeZoom + 2, 23);
                map.fitBounds(leafletBounds, {padding: [50, 50], maxZoom: fitMaxZoom});
                console.log('Fitted to orthomosaic bounds:', bounds);
            }

            console.log('Orthomosaic layer added with opacity:', orthomosaicOpacity, 'maxNativeZoom:', maxNativeZoom);
        }

        /**
         * Set or refresh the live DTM image overlay.
         * Uses L.imageOverlay with a base64 PNG data URI — no tile server, no flicker.
         * The old image stays visible until the new one renders (instant with data URIs).
         * @param {string} dataUri    - PNG base64 data URI
         * @param {string} boundsJson - JSON "[south, west, north, east]"
         */
        function setDtmLayer(dataUri, boundsJson) {
            if (!dataUri) {
                if (dtmLayer) { map.removeLayer(dtmLayer); dtmLayer = null; }
                return;
            }
            var b = JSON.parse(boundsJson);
            var leafletBounds = [[b[0], b[1]], [b[2], b[3]]];
            if (dtmLayer) {
                // Update in-place: old image stays until new one is decoded (no flicker)
                dtmLayer.setUrl(dataUri);
                dtmLayer.setBounds(leafletBounds);
            } else {
                dtmLayer = L.imageOverlay(dataUri, leafletBounds, {
                    opacity: 0.75,
                    interactive: false,
                    attribution: 'Live DTM'
                });
                dtmLayer.addTo(map);
                dtmLayer.bringToFront();
                orthoLayersToBack();
            }
        }

        /**
         * Remove orthomosaic layer
         */
        function removeOrthomosaicLayer() {
            if (orthomosaicLayer) {
                map.removeLayer(orthomosaicLayer);
                orthomosaicLayer = null;
                console.log('Orthomosaic layer removed');
            }
        }

        /**
         * Set orthomosaic opacity
         * @param {number} opacity - Opacity value (0-1)
         */
        function setOrthomosaicOpacity(opacity) {
            orthomosaicOpacity = opacity;
            if (orthomosaicLayer) {
                orthomosaicLayer.setOpacity(opacity);
                console.log('Orthomosaic opacity set to:', opacity);
            }
        }

        // --------------- Multi-layer orthomosaics ---------------
        /**
         * Add or replace an orthomosaic layer keyed by id.
         * @param {number} id - layer id
         * @param {string} url - tile URL pattern
         * @param {object} bounds - {west,south,east,north,max_native_zoom}
         * @param {number} opacity - 0-1
         * @param {boolean} fit - fit the map to this layer's bounds
         */
        function addOrthoLayer(id, url, bounds, opacity, fit) {
            if (orthoLayers[id]) {
                map.removeLayer(orthoLayers[id]);
                delete orthoLayers[id];
            }
            if (!url) { return; }
            var maxNativeZoom = (bounds && bounds.max_native_zoom) ? bounds.max_native_zoom : 15;
            var layer = L.tileLayer(url, {
                maxZoom: 23,
                maxNativeZoom: maxNativeZoom,
                opacity: (opacity !== undefined) ? opacity : 0.8,
                attribution: 'Orthomosaic',
                errorTileUrl: '',
                tileSize: 256,
                crossOrigin: true,
                keepBuffer: 4
            });
            layer.addTo(map);
            layer.bringToBack();
            osmLayer.bringToBack();
            orthoLayers[id] = layer;
            if (fit && bounds && bounds.west !== undefined) {
                var b = L.latLngBounds([bounds.south, bounds.west], [bounds.north, bounds.east]);
                var fitMaxZoom = Math.min(maxNativeZoom + 2, 23);
                map.fitBounds(b, {padding: [50, 50], maxZoom: fitMaxZoom});
            }
            console.log('Ortho layer', id, 'added, opacity', opacity);
        }

        function removeOrthoLayer(id) {
            if (orthoLayers[id]) {
                map.removeLayer(orthoLayers[id]);
                delete orthoLayers[id];
                console.log('Ortho layer', id, 'removed');
            }
        }

        function setOrthoLayerOpacity(id, opacity) {
            if (orthoLayers[id]) { orthoLayers[id].setOpacity(opacity); }
        }

        function setOrthoLayerVisible(id, visible) {
            var layer = orthoLayers[id];
            if (!layer) { return; }
            if (visible) {
                if (!map.hasLayer(layer)) { layer.addTo(map); layer.bringToBack(); osmLayer.bringToBack(); }
            } else {
                if (map.hasLayer(layer)) { map.removeLayer(layer); }
            }
        }

        // Push every orthomosaic layer to the back (below overlays, above OSM).
        function orthoLayersToBack() {
            for (var k in orthoLayers) {
                if (orthoLayers.hasOwnProperty(k) && map.hasLayer(orthoLayers[k])) {
                    orthoLayers[k].bringToBack();
                }
            }
            if (orthomosaicLayer) { orthomosaicLayer.bringToBack(); }
            osmLayer.bringToBack();
        }

        // --------------- Depth colorbar legend ---------------
        var _depthColorbarsControl = null;

        /**
         * Show/update the depth colorbar legend in the top-right corner.
         * The bar always shows shallow (warm color) at top, deep (cool color) at bottom,
         * regardless of whether values are positive (depth) or negative (elevation).
         *
         * @param {number} vmin       - Minimum value in the grid
         * @param {number} vmax       - Maximum value in the grid
         * @param {string} [gradient] - Optional CSS linear-gradient; falls back to jet_r
         */
        function setColorbar(vmin, vmax, gradient) {
            removeColorbar();

            // Default jet_r gradient (shallow=dark-red top → deep=dark-blue bottom)
            var defaultGradient = 'linear-gradient(to bottom,'
                + '#800000,#FF0000,#FFFF00,#00FFFF,#0000FF,#000080)';
            var gradientCss = (gradient && gradient.length > 0) ? gradient : defaultGradient;

            var isNegative = vmin < 0;  // negative-depth convention (e.g. -3.5 to 0)
            var nTicks = 5;

            // Map colormap direction to label direction:
            // Colormap top = low normalized value (0) → corresponds to:
            //   positive depths: vmin (shallowest, e.g. 2.5 m)
            //   negative depths: vmin (deepest,    e.g. -3.5 m) — but displayed abs
            // We want top=shallow, bottom=deep in BOTH cases.
            // For positive: top=vmin(shallow), bottom=vmax(deep) → ascending top→bottom
            // For negative: top=vmax(shallow=0), bottom=vmin(deep=-3.5) → descending top→bottom
            var topVal    = isNegative ? vmax : vmin;   // shallowest value at top
            var bottomVal = isNegative ? vmin : vmax;   // deepest value at bottom

            // Build tick labels
            var labelsHtml = '';
            for (var i = 0; i <= nTicks; i++) {
                var frac = i / nTicks;   // 0 = top, 1 = bottom
                var val  = topVal + frac * (bottomVal - topVal);
                var display = Math.abs(val).toFixed(1) + ' m';
                var topPct = (frac * 100).toFixed(1) + '%';
                labelsHtml +=
                    '<div style="position:absolute;left:0;top:' + topPct + ';'
                    + 'transform:translateY(-50%);font-size:10px;line-height:1;'
                    + 'white-space:nowrap;color:#333;">' + display + '</div>';
            }

            var DepthColorbar = L.Control.extend({
                options: { position: 'topright' },
                onAdd: function() {
                    var div = L.DomUtil.create('div', '');
                    L.DomEvent.disableClickPropagation(div);
                    L.DomEvent.disableScrollPropagation(div);
                    div.innerHTML =
                        '<div style="background:rgba(255,255,255,0.92);border-radius:7px;'
                        + 'padding:8px 10px 8px 8px;box-shadow:0 1px 5px rgba(0,0,0,0.35);'
                        + 'user-select:none;">'
                        +   '<div style="font-size:10px;font-weight:600;text-align:center;'
                        +        'color:#333;margin-bottom:5px;letter-spacing:0.3px;">Profondità</div>'
                        +   '<div style="display:flex;gap:6px;align-items:stretch;">'
                        +     '<div style="width:18px;height:160px;flex-shrink:0;border-radius:3px;'
                        +          'border:1px solid #bbb;background:' + gradientCss + ';"></div>'
                        +     '<div style="position:relative;width:38px;height:160px;">'
                        +       labelsHtml
                        +     '</div>'
                        +   '</div>'
                        + '</div>';
                    return div;
                }
            });
            _depthColorbarsControl = new DepthColorbar();
            map.addControl(_depthColorbarsControl);
        }

        /** Remove the depth colorbar legend from the map. */
        function removeColorbar() {
            if (_depthColorbarsControl) {
                map.removeControl(_depthColorbarsControl);
                _depthColorbarsControl = null;
            }
        }

        /**
         * Update vessel trail.
         * msg = { mode: 'delta'|'full'|'clear', points: [...] }
         */
        function updateVesselData(msg) {
            var mode   = msg.mode   || 'delta';
            var points = msg.points || [];

            if (mode === 'clear') {
                // Clear trail only — keep the vessel marker in place
                if (vesselPolyline) { map.removeLayer(vesselPolyline); vesselPolyline = null; }
                vesselPositions = [];
                return;
            }

            if (mode === 'full') {
                // Full rebuild (map reload)
                vesselPositions = points.map(function(v) { return [v.lat, v.lon]; });
                if (vesselPolyline) {
                    vesselPolyline.setLatLngs(vesselPositions);
                    vesselPolyline.setStyle({color: vesselTrailOpts.color, weight: vesselTrailOpts.lineWeight, opacity: vesselTrailOpts.opacity});
                } else if (vesselPositions.length > 1) {
                    vesselPolyline = L.polyline(vesselPositions, {
                        color: vesselTrailOpts.color, weight: vesselTrailOpts.lineWeight, opacity: vesselTrailOpts.opacity
                    }).addTo(map);
                }
            } else {
                // delta — add only the new points
                points.forEach(function(v) {
                    var p = [v.lat, v.lon];
                    vesselPositions.push(p);
                    if (!vesselPolyline) {
                        if (vesselPositions.length >= 2) {
                            vesselPolyline = L.polyline(vesselPositions, {
                                color: vesselTrailOpts.color, weight: vesselTrailOpts.lineWeight, opacity: vesselTrailOpts.opacity
                            }).addTo(map);
                        }
                    } else {
                        vesselPolyline.addLatLng(p);
                    }
                });
            }

            if (points.length === 0) return;
            var latest = points[points.length - 1];
            var markerId = latest.mmsi || latest.target_id || 'vessel';
            updateOrCreateVesselMarker(markerId, latest, true);
            lastVesselPosition = [latest.lat, latest.lon];

            // Auto-fit on very first point ever
            if (autoFit && vesselPositions.length > 0) {
                map.setView(vesselPositions[vesselPositions.length - 1], 15);
                autoFit = false;
            }
        }

        /**
         * Set trail appearance options from Python settings.
         * @param {string|Object} optsJson - JSON string or object:
         *   { drone: {color, lineWeight, pointRadius, opacity},
         *     vessel: {color, lineWeight, opacity} }
         */
        function setTrailOptions(optsJson) {
            var opts = (typeof optsJson === 'string') ? JSON.parse(optsJson) : optsJson;
            if (opts.drone) {
                Object.assign(droneTrailOpts, opts.drone);
                if (dronePolyline) {
                    dronePolyline.setStyle({
                        color:   droneTrailOpts.color,
                        weight:  droneTrailOpts.lineWeight,
                        opacity: droneTrailOpts.opacity
                    });
                }
                // Rebuild point markers with new colour/radius
                if (droneTrailStyle === 'points' || droneTrailStyle === 'both') {
                    drawDroneTrail();
                }
                // Recreate drone icon with new marker color
                if (opts.drone.markerColor !== undefined) {
                    updateDroneHeading(currentDroneHeading);
                }
            }
            if (opts.vessel) {
                Object.assign(vesselTrailOpts, opts.vessel);
                if (vesselPolyline) {
                    vesselPolyline.setStyle({
                        color:   vesselTrailOpts.color,
                        weight:  vesselTrailOpts.lineWeight,
                        opacity: vesselTrailOpts.opacity
                    });
                }
                // Update existing vessel hull polygons
                if (opts.vessel.markerColor !== undefined) {
                    Object.values(vesselMarkers).forEach(function(marker) {
                        if (marker._isHull) {
                            marker.setStyle({color: vesselTrailOpts.markerColor, fillColor: vesselTrailOpts.markerColor});
                        }
                    });
                }
            }
        }

        /**
         * Set drone trail style
         * @param {string} style - 'line', 'points', or 'both'
         */
        function setDroneTrailStyle(style) {
            console.log('Setting drone trail style:', style);
            droneTrailStyle = style;

            // Clear existing trail visualizations
            if (dronePolyline) {
                map.removeLayer(dronePolyline);
                dronePolyline = null;
            }
            droneTrailPointsLayer.clearLayers();

            // Redraw trail with new style if we have positions
            if (dronePositions.length > 0) {
                drawDroneTrail();
            }
        }

        /**
         * Full-redraw of drone trail from dronePositions (used after style change or full reload).
         */
        function drawDroneTrail() {
            if (droneTrailStyle === 'line' || droneTrailStyle === 'both') {
                if (dronePolyline) {
                    dronePolyline.setLatLngs(dronePositions);
                    dronePolyline.setStyle({color: droneTrailOpts.color, weight: droneTrailOpts.lineWeight, opacity: droneTrailOpts.opacity});
                } else if (dronePositions.length > 1) {
                    dronePolyline = L.polyline(dronePositions, {
                        color: droneTrailOpts.color, weight: droneTrailOpts.lineWeight, opacity: droneTrailOpts.opacity
                    }).addTo(map);
                }
            }
            if (droneTrailStyle === 'points' || droneTrailStyle === 'both') {
                droneTrailPointsLayer.clearLayers();
                lastDroneCircleMarker = null;
                var r = droneTrailOpts.pointRadius;
                dronePositions.forEach(function(pos, index) {
                    var isLatest = (index === dronePositions.length - 1);
                    var cm = L.circleMarker(pos, {
                        radius: isLatest ? r + 2 : r,
                        fillColor: droneTrailOpts.color,
                        color: isLatest ? '#800000' : droneTrailOpts.color,
                        weight: isLatest ? 1 : 0,
                        opacity: 1,
                        fillOpacity: isLatest ? 1 : droneTrailOpts.opacity
                    });
                    droneTrailPointsLayer.addLayer(cm);
                    if (isLatest) lastDroneCircleMarker = cm;
                });
            }
        }

        /**
         * Incremental update: add only the new points to the drone trail.
         * Called in delta mode — O(newPoints) instead of O(totalPoints).
         */
        function drawDroneTrailDelta(newPoints) {
            if (droneTrailStyle === 'line' || droneTrailStyle === 'both') {
                newPoints.forEach(function(p) {
                    if (!dronePolyline) {
                        if (dronePositions.length >= 2) {
                            dronePolyline = L.polyline(dronePositions, {
                                color: droneTrailOpts.color, weight: droneTrailOpts.lineWeight, opacity: droneTrailOpts.opacity
                            }).addTo(map);
                        }
                    } else {
                        dronePolyline.addLatLng(p);
                    }
                });
            }
            if (droneTrailStyle === 'points' || droneTrailStyle === 'both') {
                var r = droneTrailOpts.pointRadius;
                // Downgrade the previous "latest" circle to a normal dot
                if (lastDroneCircleMarker) {
                    lastDroneCircleMarker.setRadius(r);
                    lastDroneCircleMarker.setStyle({fillColor: droneTrailOpts.color, color: droneTrailOpts.color, weight: 0});
                }
                newPoints.forEach(function(p, i) {
                    var isLatest = (i === newPoints.length - 1);
                    var cm = L.circleMarker(p, {
                        radius: isLatest ? r + 2 : r,
                        fillColor: droneTrailOpts.color,
                        color: isLatest ? '#800000' : droneTrailOpts.color,
                        weight: isLatest ? 1 : 0,
                        opacity: 1,
                        fillOpacity: isLatest ? 1 : droneTrailOpts.opacity
                    });
                    droneTrailPointsLayer.addLayer(cm);
                    if (isLatest) lastDroneCircleMarker = cm;
                });
            }
        }

        // Timer for arrow auto-hide (no new data)
        var arrowHideTimer = null;

        /**
         * Show animated arrow from vessel to drone position
         * Called when a new drone fix is received
         * Arrow stays visible until 5 seconds pass without receiving new data
         */
        function showVesselToDroneArrow() {
            // Need both positions
            if (!lastVesselPosition || !lastDronePosition) {
                return;
            }

            // Clear previous hide timer (new data arrived)
            if (arrowHideTimer) {
                clearTimeout(arrowHideTimer);
                arrowHideTimer = null;
            }

            // Clear pulse animation timer
            if (arrowAnimationTimer) {
                clearTimeout(arrowAnimationTimer);
                arrowAnimationTimer = null;
            }

            var vesselLatLng = L.latLng(lastVesselPosition[0], lastVesselPosition[1]);
            var droneLatLng = L.latLng(lastDronePosition[0], lastDronePosition[1]);

            // Check if arrow already exists - just update positions
            if (vesselToDroneArrow) {
                // Update existing arrow positions
                vesselToDroneArrow.eachLayer(function(layer) {
                    if (layer._isArrowLine) {
                        layer.setLatLngs([vesselLatLng, droneLatLng]);
                    }
                });
                // Recalculate and update arrowhead
                updateArrowHead(vesselLatLng, droneLatLng);
            } else {
                // Create new arrow
                createArrow(vesselLatLng, droneLatLng);
            }

            // Set timer to hide arrow after 5 seconds without new data
            arrowHideTimer = setTimeout(function() {
                console.log('Arrow hide timer fired (5s no new data)');
                if (vesselToDroneArrow) {
                    map.removeLayer(vesselToDroneArrow);
                    vesselToDroneArrow = null;
                }
                arrowHideTimer = null;
            }, 5000);
        }

        /**
         * Create the arrow from vessel to drone
         */
        function createArrow(vesselLatLng, droneLatLng) {
            // Create the main line
            var arrowLine = L.polyline([vesselLatLng, droneLatLng], {
                color: '#FF6600',
                weight: 3,
                opacity: 0.9,
                dashArray: '10, 5'
            });
            arrowLine._isArrowLine = true;

            // Calculate arrowhead (fixed small size: 5 meters)
            var arrowHead = createArrowHead(vesselLatLng, droneLatLng);

            // Create a layer group for the arrow
            vesselToDroneArrow = L.layerGroup([arrowLine, arrowHead]).addTo(map);

            // Brief pulse animation on creation
            var originalOpacity = 0.9;
            arrowLine.setStyle({opacity: 0.5});
            arrowHead.setStyle({opacity: 0.5});

            arrowAnimationTimer = setTimeout(function() {
                if (vesselToDroneArrow) {
                    arrowLine.setStyle({opacity: originalOpacity});
                    arrowHead.setStyle({opacity: originalOpacity});
                }
            }, 150);

            console.log('Arrow created: vessel -> drone, distance:', vesselLatLng.distanceTo(droneLatLng).toFixed(1), 'm');
        }

        /**
         * Calculate arrowhead size in meters based on current zoom
         * Returns size that appears ~8 pixels on screen (small fixed size)
         */
        function getArrowHeadSize() {
            var zoom = map.getZoom();
            var metersPerPixel = 156543.03392 * Math.cos(map.getCenter().lat * Math.PI / 180) / Math.pow(2, zoom);
            return metersPerPixel * 8;  // 8 pixels on screen
        }

        /**
         * Create arrowhead as filled triangle (polygon)
         * Arrow points FROM vessel TO drone (punta sul drone)
         */
        function createArrowHead(vesselLatLng, droneLatLng) {
            // Angle from vessel to drone
            var angle = Math.atan2(
                droneLatLng.lng - vesselLatLng.lng,
                droneLatLng.lat - vesselLatLng.lat
            );

            // Small arrowhead size based on zoom
            var arrowSize = getArrowHeadSize();
            var arrowAngle = Math.PI / 7;  // ~25 degrees (narrower)

            // Convert meters to degrees
            var metersPerDegreeLat = 111320;
            var metersPerDegreeLon = 111320 * Math.cos(droneLatLng.lat * Math.PI / 180);

            // Calculate arrowhead points - triangolo con punta sul drone
            var arrow1Lat = droneLatLng.lat - (arrowSize * Math.cos(angle - arrowAngle)) / metersPerDegreeLat;
            var arrow1Lon = droneLatLng.lng - (arrowSize * Math.sin(angle - arrowAngle)) / metersPerDegreeLon;
            var arrow2Lat = droneLatLng.lat - (arrowSize * Math.cos(angle + arrowAngle)) / metersPerDegreeLat;
            var arrow2Lon = droneLatLng.lng - (arrowSize * Math.sin(angle + arrowAngle)) / metersPerDegreeLon;

            // Filled triangle (polygon instead of polyline)
            var arrowHead = L.polygon([
                droneLatLng,
                [arrow1Lat, arrow1Lon],
                [arrow2Lat, arrow2Lon]
            ], {
                color: '#FF6600',
                fillColor: '#FF6600',
                fillOpacity: 1,
                weight: 1,
                opacity: 0.9
            });
            arrowHead._isArrowHead = true;

            return arrowHead;
        }

        /**
         * Update arrowhead position when arrow is moved
         */
        function updateArrowHead(vesselLatLng, droneLatLng) {
            if (!vesselToDroneArrow) return;

            // Angle from vessel to drone
            var angle = Math.atan2(
                droneLatLng.lng - vesselLatLng.lng,
                droneLatLng.lat - vesselLatLng.lat
            );

            // Small arrowhead size based on zoom
            var arrowSize = getArrowHeadSize();
            var arrowAngle = Math.PI / 7;  // ~25 degrees

            var metersPerDegreeLat = 111320;
            var metersPerDegreeLon = 111320 * Math.cos(droneLatLng.lat * Math.PI / 180);

            // Triangolo con punta sul drone
            var arrow1Lat = droneLatLng.lat - (arrowSize * Math.cos(angle - arrowAngle)) / metersPerDegreeLat;
            var arrow1Lon = droneLatLng.lng - (arrowSize * Math.sin(angle - arrowAngle)) / metersPerDegreeLon;
            var arrow2Lat = droneLatLng.lat - (arrowSize * Math.cos(angle + arrowAngle)) / metersPerDegreeLat;
            var arrow2Lon = droneLatLng.lng - (arrowSize * Math.sin(angle + arrowAngle)) / metersPerDegreeLon;

            vesselToDroneArrow.eachLayer(function(layer) {
                if (layer._isArrowHead) {
                    layer.setLatLngs([
                        droneLatLng,
                        [arrow1Lat, arrow1Lon],
                        [arrow2Lat, arrow2Lon]
                    ]);
                }
            });
        }

        // Update arrowhead size + GIS label visibility when zoom changes
        map.on('zoomend', function() {
            if (vesselToDroneArrow && lastVesselPosition && lastDronePosition) {
                var vesselLatLng = L.latLng(lastVesselPosition[0], lastVesselPosition[1]);
                var droneLatLng = L.latLng(lastDronePosition[0], lastDronePosition[1]);
                updateArrowHead(vesselLatLng, droneLatLng);
            }
            // Show/hide GIS contour labels based on zoom level
            var z = map.getZoom();
            for (var _lid in gisLayers) {
                var _gl = gisLayers[_lid];
                if (!_gl.labels || _gl.labelMinZoom === undefined) continue;
                if (z >= _gl.labelMinZoom) {
                    if (!map.hasLayer(_gl.labels)) _gl.labels.addTo(map);
                } else {
                    if (map.hasLayer(_gl.labels)) map.removeLayer(_gl.labels);
                }
            }
        });

        /**
         * Update drone trail.
         * msg = { mode: 'delta'|'full'|'clear', points: [...] }
         */
        function updateDroneData(msg) {
            var mode   = msg.mode   || 'delta';
            var points = msg.points || [];

            if (mode === 'clear') {
                // Clear trail only — keep drone marker
                if (dronePolyline) { map.removeLayer(dronePolyline); dronePolyline = null; }
                droneTrailPointsLayer.clearLayers();
                lastDroneCircleMarker = null;
                dronePositions = [];
                return;
            }

            if (mode === 'full') {
                // Full rebuild (map reload) — replace everything
                dronePositions = points.map(function(d) { return [d.lat, d.lon]; });
                if (dronePolyline) { map.removeLayer(dronePolyline); dronePolyline = null; }
                droneTrailPointsLayer.clearLayers();
                lastDroneCircleMarker = null;
                drawDroneTrail();
            } else {
                // delta — incremental add
                var newLatLngs = points.map(function(d) { return [d.lat, d.lon]; });
                newLatLngs.forEach(function(p) { dronePositions.push(p); });
                drawDroneTrailDelta(newLatLngs);
            }

            if (points.length === 0) return;
            var latest = points[points.length - 1];
            var markerId = latest.drone_id || latest.target_id || 'drone';
            updateOrCreateDroneMarker(markerId, latest, true);
            lastDronePosition = [latest.lat, latest.lon];
            showVesselToDroneArrow();
        }

        /**
         * Update manual pins with custom styling, drag & drop, and context menu
         * @param {Array} pins - Array of pin objects with {id, title, lat, lon, timestamp, notes, depth, style}
         * style: {color, icon, labelVisible}
         */
        function updatePins(pins) {
            console.log('updatePins called with', pins.length, 'pins');
            if (pins.length > 0) {
                console.log('First pin:', JSON.stringify(pins[0]));
            }

            // Clear existing pins
            pinsLayer.clearLayers();
            console.log('pinsLayer cleared');

            pins.forEach(function(pin) {
                // Get style options with defaults
                var style = pin.style || {};
                var pinColor = style.color || 'red';
                var pinIcon = style.icon || 'map-marker';
                var labelVisible = style.labelVisible || false;

                // Map color names to AwesomeMarkers colors (all supported colors)
                var markerColorMap = {
                    'red': 'red',
                    'darkred': 'darkred',
                    'lightred': 'lightred',
                    'orange': 'orange',
                    'beige': 'beige',
                    'green': 'green',
                    'darkgreen': 'darkgreen',
                    'lightgreen': 'lightgreen',
                    'blue': 'blue',
                    'lightblue': 'lightblue',
                    'cadetblue': 'cadetblue',
                    'purple': 'purple',
                    'darkpurple': 'darkpurple',
                    'white': 'white',
                    'gray': 'gray',
                    'lightgray': 'lightgray',
                    'black': 'black',
                };
                var markerColor = markerColorMap[pinColor] || 'red';

                // Create marker with DRAGGABLE option
                var marker = L.marker([pin.lat, pin.lon], {
                    icon: L.AwesomeMarkers.icon({
                        icon: pinIcon,
                        prefix: 'fa',
                        markerColor: markerColor
                    }),
                    draggable: true  // Enable drag & drop
                });

                // Store pin ID on marker for reference
                marker._pinId = pin.id;
                marker._pinData = pin;

                // Build popup content
                var popupContent = '<div style="min-width: 180px;">';
                popupContent += '<h4 style="margin: 0 0 8px 0;">' + (pin.title || 'Pin') + '</h4>';
                popupContent += '<table style="width: 100%; font-size: 12px;">';
                popupContent += '<tr><td><b>Lat:</b></td><td>' + pin.lat.toFixed(6) + '</td></tr>';
                popupContent += '<tr><td><b>Lon:</b></td><td>' + pin.lon.toFixed(6) + '</td></tr>';
                if (pin.depth !== undefined && pin.depth !== null && pin.depth !== '') {
                    popupContent += '<tr><td><b>Depth:</b></td><td>' + pin.depth + ' m</td></tr>';
                }
                if (pin.timestamp) {
                    // Format timestamp for display
                    var ts = pin.timestamp;
                    if (ts.length > 19) ts = ts.substring(0, 19).replace('T', ' ');
                    popupContent += '<tr><td><b>Time:</b></td><td>' + ts + '</td></tr>';
                }
                popupContent += '</table>';
                if (pin.notes) {
                    popupContent += '<hr style="margin: 8px 0;">';
                    popupContent += '<div style="font-size: 11px; white-space: pre-wrap;">' + pin.notes + '</div>';
                }
                popupContent += '</div>';

                marker.bindPopup(popupContent);

                // Label tooltip - permanent if labelVisible is true
                if (labelVisible) {
                    marker.bindTooltip(pin.title || 'Pin', {
                        permanent: true,
                        direction: 'top',
                        offset: [0, -35],
                        className: 'pin-label'
                    });
                } else {
                    marker.bindTooltip(pin.title || 'Pin', {
                        permanent: false,
                        direction: 'top'
                    });
                }

                // Right-click on pin shows context menu
                marker.on('contextmenu', function(e) {
                    L.DomEvent.stopPropagation(e);
                    if (e.originalEvent) {
                        e.originalEvent.preventDefault();
                    }
                    console.log('Right-click on pin:', marker._pinId);
                    // Get marker position for context menu
                    var markerLatLng = marker.getLatLng();
                    showPinContextMenu(e, marker._pinId, markerLatLng.lat, markerLatLng.lng);
                });

                // Drag end - send new position to Python for confirmation
                marker.on('dragend', function(e) {
                    var newPos = e.target.getLatLng();
                    console.log('Pin dragged:', marker._pinId, 'to', newPos.lat, newPos.lng);
                    if (bridge) {
                        bridge.on_pin_drag_end(marker._pinId, newPos.lat, newPos.lng);
                    }
                });

                marker.addTo(pinsLayer);
                console.log('Pin added to layer:', pin.id, pin.title);
            });
            console.log('All pins added, pinsLayer has', pinsLayer.getLayers().length, 'layers');
        }

        /**
         * Create hull shape template in vessel-local coordinates (only once per vessel)
         * Returns points in meters relative to CRP at origin
         * @param {number} length - Vessel length in meters
         * @param {number} width - Vessel width in meters
         * @param {object} crp - CRP position {x: meters_from_stern, y: meters_from_port}
         */
        function createHullTemplate(length, width, crp) {
            var vesselLength = length || 10;  // vessel length
            var vesselWidth = width || 3;    // vessel width

            // Calculate CRP offset from stern
            var crpXFromStern = (crp && crp.x !== undefined) ? crp.x : 0;
            var crpYFromPort = (crp && crp.y !== undefined) ? crp.y : 0;

            // Create boat hull shape in vessel coordinate system
            // Origin at STERN (back), X points towards BOW (front)
            var points = [];

            // Stern (back) - full width
            points.push([0, 0]);
            points.push([0, vesselWidth]);

            // Starboard side - smooth curve
            var numSide = 10;
            for (var i = 1; i < numSide; i++) {
                var t = i / numSide;
                var x = vesselLength * t * 0.9;
                var y = vesselWidth - (vesselWidth * 0.35) * (t * t);  // quadratic taper
                points.push([x, y]);
            }

            // Bow - rounded tip
            var bowW = vesselWidth * 0.3;
            points.push([vesselLength * 0.92, vesselWidth/2 + bowW/2]);
            points.push([vesselLength * 0.96, vesselWidth/2 + bowW/4]);
            points.push([vesselLength, vesselWidth/2]);  // tip
            points.push([vesselLength * 0.96, vesselWidth/2 - bowW/4]);
            points.push([vesselLength * 0.92, vesselWidth/2 - bowW/2]);

            // Port side - smooth curve (mirror)
            for (var i = numSide - 1; i >= 1; i--) {
                var t = i / numSide;
                var x = vesselLength * t * 0.9;
                var y = (vesselWidth * 0.35) * (t * t);  // mirror
                points.push([x, y]);
            }

            // Transform points to place CRP at origin
            var template = [];
            for (var i = 0; i < points.length; i++) {
                var x = points[i][0] - crpXFromStern;
                var y = points[i][1] - (vesselWidth/2 + crpYFromPort);
                template.push([x, y]);
            }

            return template;
        }

        /**
         * Transform hull template to lat/lon coordinates (fast)
         * @param {Array} template - Hull template in meters relative to CRP
         * @param {number} lat - Vessel latitude (CRP position)
         * @param {number} lon - Vessel longitude (CRP position)
         * @param {number} heading - Vessel heading in degrees (0° = North)
         */
        function transformHullToLatLon(template, lat, lon, heading) {
            var metersPerDegreeLat = 111320;
            var metersPerDegreeLon = 111320 * Math.cos(lat * Math.PI / 180);
            var headingRad = heading * Math.PI / 180;

            var cosH = Math.cos(headingRad);
            var sinH = Math.sin(headingRad);

            var latLonPoints = [];
            for (var i = 0; i < template.length; i++) {
                var x = template[i][0];
                var y = template[i][1];

                // Rotate by heading
                var rotatedX = x * cosH - y * sinH;
                var rotatedY = x * sinH + y * cosH;

                // Convert to lat/lon
                latLonPoints.push([
                    lat + (rotatedX / metersPerDegreeLat),
                    lon + (rotatedY / metersPerDegreeLon)
                ]);
            }

            return latLonPoints;
        }

        /**
         * Update or create a vessel marker (INCREMENTAL)
         * Uses zoom-dependent display: simple icon at low zoom, hull shape at high zoom
         */
        function updateOrCreateVesselMarker(markerId, vessel, isCurrent) {
            var existingMarker = vesselMarkers[markerId];
            var currentZoom = map.getZoom();
            // Always use hull shape if dimensions are available (no zoom restriction)
            var useHullShape = vessel.length && vessel.width && vessel.heading !== undefined;

            // Debug log (disabled for performance)
            // console.log('[Vessel Marker] ID:', markerId, 'Zoom:', currentZoom, 'Length:', vessel.length, 'Width:', vessel.width, 'Heading:', vessel.heading, 'UseHull:', useHullShape);

            // Remove existing marker if switching between icon/hull modes
            if (existingMarker && existingMarker._isHull !== useHullShape) {
                vesselLayer.removeLayer(existingMarker);
                existingMarker = null;
                delete vesselMarkers[markerId];
            }

            if (useHullShape) {
                // High zoom: render hull shape with device markers
                if (existingMarker) {
                    // Update hull position and rotation using cached template
                    if (!existingMarker._hullTemplate) {
                        // Create template if not exists (shouldn't happen, but just in case)
                        existingMarker._hullTemplate = createHullTemplate(vessel.length, vessel.width, vessel.crp);
                    }
                    var hullPoints = transformHullToLatLon(existingMarker._hullTemplate, vessel.lat, vessel.lon, vessel.heading);
                    existingMarker.setLatLngs(hullPoints);

                    // Update CRP marker (first device marker is always CRP)
                    if (existingMarker._deviceMarkers && existingMarker._deviceMarkers.length > 0) {
                        existingMarker._deviceMarkers[0].setLatLng([vessel.lat, vessel.lon]);

                        // Update device markers positions (skip CRP which is at index 0)
                        if (vessel.devices && vessel.devices.length > 0) {
                            for (var i = 0; i < vessel.devices.length; i++) {
                                var device = vessel.devices[i];
                                var deviceMarkerIndex = i + 1;  // +1 because CRP is at index 0

                                if (deviceMarkerIndex < existingMarker._deviceMarkers.length) {
                                    // Calculate device position
                                    var deviceX = device.position.x || 0;
                                    var deviceY = device.position.y || 0;

                                    var headingRad = (vessel.heading || 0) * Math.PI / 180;
                                    var rotatedX = deviceX * Math.cos(headingRad) - deviceY * Math.sin(headingRad);
                                    var rotatedY = deviceX * Math.sin(headingRad) + deviceY * Math.cos(headingRad);

                                    var metersPerDegreeLat = 111320;
                                    var metersPerDegreeLon = 111320 * Math.cos(vessel.lat * Math.PI / 180);
                                    var deviceLat = vessel.lat + (rotatedX / metersPerDegreeLat);
                                    var deviceLon = vessel.lon + (rotatedY / metersPerDegreeLon);

                                    existingMarker._deviceMarkers[deviceMarkerIndex].setLatLng([deviceLat, deviceLon]);
                                }
                            }
                        }
                    }
                } else {
                    // Create hull polygon and cache the template
                    var hullTemplate = createHullTemplate(vessel.length, vessel.width, vessel.crp);
                    var hullPoints = transformHullToLatLon(hullTemplate, vessel.lat, vessel.lon, vessel.heading);
                    var color = vessel.color || vesselTrailOpts.markerColor || 'rgba(0, 102, 204, 0.8)';

                    // Extract RGB from rgba string
                    var fillColor = color.replace('rgba', 'rgb').replace(/,\s*[\d.]+\)/, ')');

                    existingMarker = L.polygon(hullPoints, {
                        color: fillColor,
                        fillColor: fillColor,
                        fillOpacity: 0.6,
                        weight: 2,
                        pane: 'overlayPane'  // Hull on default pane
                    });

                    existingMarker._isHull = true;
                    existingMarker._hullTemplate = hullTemplate;  // Cache template for updates
                    existingMarker._deviceMarkers = [];

                    // The GPS position (vessel.lat, vessel.lon) IS the CRP position
                    // Create CRP marker (red circle at GPS position)
                    var crpMarker = L.circleMarker([vessel.lat, vessel.lon], {
                        radius: 5,
                        fillColor: '#ff0000',
                        color: '#ffffff',
                        weight: 2,
                        opacity: 1,
                        fillOpacity: 0.9,
                        pane: 'markerPane'  // CRP on marker pane (above overlays)
                    });
                    crpMarker.bindTooltip('CRP (Center Reference Point)', {permanent: false});
                    crpMarker.addTo(vesselLayer);
                    existingMarker._deviceMarkers.push(crpMarker);

                    // Add device markers with their specific positions
                    if (vessel.devices && vessel.devices.length > 0) {
                        vessel.devices.forEach(function(device) {
                            // Device position is relative to CRP in meters
                            // Transform: device offset (from CRP) -> rotate by heading -> convert to lat/lon
                            var deviceX = device.position.x || 0;  // meters from CRP (positive = forward)
                            var deviceY = device.position.y || 0;  // meters from CRP (positive = starboard)

                            // Rotate by vessel heading
                            var headingRad = (vessel.heading || 0) * Math.PI / 180;
                            var rotatedX = deviceX * Math.cos(headingRad) - deviceY * Math.sin(headingRad);
                            var rotatedY = deviceX * Math.sin(headingRad) + deviceY * Math.cos(headingRad);

                            // Convert to lat/lon offset from CRP (which is at vessel.lat, vessel.lon)
                            var metersPerDegreeLat = 111320;
                            var metersPerDegreeLon = 111320 * Math.cos(vessel.lat * Math.PI / 180);
                            var deviceLat = vessel.lat + (rotatedX / metersPerDegreeLat);
                            var deviceLon = vessel.lon + (rotatedY / metersPerDegreeLon);

                            // Choose color based on device type and name
                            var deviceColor = '#00ff00';  // default green
                            var deviceTypeStr = (device.type || '').toLowerCase();
                            var deviceNameStr = (device.name || '').toLowerCase();

                            // Check both type and name for device identification
                            if (deviceTypeStr.includes('gnss') || deviceTypeStr.includes('gps') ||
                                deviceNameStr.includes('gnss') || deviceNameStr.includes('gps') ||
                                deviceNameStr.includes('trimble')) {
                                deviceColor = '#0088ff';  // blue for GNSS
                            } else if (deviceTypeStr.includes('imu') || deviceTypeStr.includes('ahrs') ||
                                       deviceNameStr.includes('imu') || deviceNameStr.includes('ahrs') ||
                                       deviceNameStr.includes('dicam')) {
                                deviceColor = '#ff8800';  // orange for IMU
                            } else if (deviceTypeStr.includes('usbl') || deviceNameStr.includes('usbl')) {
                                deviceColor = '#ff00ff';  // magenta for USBL
                            }

                            var deviceMarker = L.circleMarker([deviceLat, deviceLon], {
                                radius: 6,
                                fillColor: deviceColor,
                                color: '#ffffff',
                                weight: 2,
                                opacity: 1,
                                fillOpacity: 0.9,
                                pane: 'markerPane'  // Devices on marker pane (above hull polygon)
                            });

                            // Bind tooltip with better formatting
                            var tooltipText = '<b>' + device.name + '</b><br>Type: ' + (device.type || 'unknown');
                            deviceMarker.bindTooltip(tooltipText, {
                                permanent: false,
                                direction: 'top',
                                offset: [0, -10]
                            });

                            deviceMarker.addTo(vesselLayer);
                            existingMarker._deviceMarkers.push(deviceMarker);
                        });
                    }

                    existingMarker.addTo(vesselLayer);
                    vesselMarkers[markerId] = existingMarker;
                }
            } else {
                // Low zoom: use simple icon marker
                if (existingMarker) {
                    existingMarker.setLatLng([vessel.lat, vessel.lon]);
                } else {
                    var markerColor = isCurrent ? 'darkblue' : 'blue';

                    existingMarker = L.marker([vessel.lat, vessel.lon], {
                        icon: L.AwesomeMarkers.icon({
                            icon: 'ship',
                            prefix: 'fa',
                            markerColor: markerColor
                        })
                    });

                    existingMarker._isHull = false;
                    existingMarker.addTo(vesselLayer);
                    vesselMarkers[markerId] = existingMarker;
                }
            }

            // Update popup content
            var popupContent = '<div style="min-width: 200px;">';
            popupContent += '<h4>Vessel ' + (isCurrent ? '(NOW)' : '') + '</h4>';
            popupContent += '<table style="width: 100%;">';
            popupContent += '<tr><td><b>ID:</b></td><td>' + (vessel.target_id || vessel.mmsi || 'N/A') + '</td></tr>';
            popupContent += '<tr><td><b>Lat:</b></td><td>' + vessel.lat.toFixed(6) + '°</td></tr>';
            popupContent += '<tr><td><b>Lon:</b></td><td>' + vessel.lon.toFixed(6) + '°</td></tr>';
            if (vessel.length !== undefined && vessel.length !== null) {
                popupContent += '<tr><td><b>Length:</b></td><td>' + vessel.length.toFixed(2) + ' m</td></tr>';
            }
            if (vessel.width !== undefined && vessel.width !== null) {
                popupContent += '<tr><td><b>Width:</b></td><td>' + vessel.width.toFixed(2) + ' m</td></tr>';
            }
            if (vessel.alt !== undefined && vessel.alt !== null) {
                popupContent += '<tr><td><b>Alt:</b></td><td>' + vessel.alt.toFixed(2) + ' m</td></tr>';
            }
            if (vessel.heading !== undefined && vessel.heading !== null) {
                popupContent += '<tr><td><b>Heading:</b></td><td>' + vessel.heading.toFixed(1) + '°</td></tr>';
            }
            if (vessel.timestamp) {
                popupContent += '<tr><td><b>Time:</b></td><td>' + vessel.timestamp + '</td></tr>';
            }
            popupContent += '</table></div>';

            existingMarker.bindPopup(popupContent);
            existingMarker.bindTooltip('Vessel ' + (vessel.target_id || vessel.mmsi || 'N/A') + (isCurrent ? ' (NOW)' : ''));

            if (isCurrent) {
                currentVesselMarker = existingMarker;
            }
        }

        // Store last vessel data for reference
        var lastVesselData = [];
        // Note: No longer need to re-render on zoom change since hull is always shown

        /**
         * Update or create a drone marker (INCREMENTAL)
         */
        // Current drone heading (degrees, updated from MQTT)
        var currentDroneHeading = 0;

        /**
         * Create SVG div icon for drone (triangle pointing North by default)
         * @param {number} heading - Heading in degrees (0=North)
         */
        function createDroneIcon(heading) {
            var fill = droneTrailOpts.markerColor;
            var svg = '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">' +
                      '<polygon points="12,2 22,22 12,17 2,22" ' +
                      'fill="' + fill + '" stroke="#333" stroke-width="1.5"/>' +
                      '</svg>';
            return L.divIcon({
                html: '<div style="transform: rotate(' + heading + 'deg); width:24px; height:24px;">' + svg + '</div>',
                className: '',
                iconSize: [24, 24],
                iconAnchor: [12, 12],
                popupAnchor: [0, -12]
            });
        }

        /**
         * Update drone marker heading (called when MQTT heading arrives)
         * @param {number} heading - Heading in degrees
         */
        function updateDroneHeading(heading) {
            currentDroneHeading = heading;
            // Update all existing drone markers
            Object.values(droneMarkers).forEach(function(marker) {
                marker.setIcon(createDroneIcon(heading));
            });
        }

        function updateOrCreateDroneMarker(markerId, drone, isCurrent) {
            var existingMarker = droneMarkers[markerId];

            if (existingMarker) {
                // Update existing marker position
                existingMarker.setLatLng([drone.lat, drone.lon]);
            } else {
                // Create new marker with triangle SVG icon
                existingMarker = L.marker([drone.lat, drone.lon], {
                    icon: createDroneIcon(currentDroneHeading)
                });

                existingMarker.addTo(droneLayer);
                droneMarkers[markerId] = existingMarker;
            }

            // Update popup content
            var popupContent = '<div style="min-width: 200px;">';
            popupContent += '<h4>Drone ' + (isCurrent ? '(NOW)' : '') + '</h4>';
            popupContent += '<table style="width: 100%;">';
            popupContent += '<tr><td><b>ID:</b></td><td>' + (drone.drone_id || drone.target_id || 'N/A') + '</td></tr>';
            popupContent += '<tr><td><b>Lat:</b></td><td>' + drone.lat.toFixed(6) + '°</td></tr>';
            popupContent += '<tr><td><b>Lon:</b></td><td>' + drone.lon.toFixed(6) + '°</td></tr>';
            if (drone.depth !== undefined && drone.depth !== null) {
                popupContent += '<tr><td><b>Depth:</b></td><td>' + drone.depth.toFixed(2) + ' m</td></tr>';
            }
            if (drone.timestamp) {
                popupContent += '<tr><td><b>Time:</b></td><td>' + drone.timestamp + '</td></tr>';
            }
            popupContent += '</table></div>';

            existingMarker.bindPopup(popupContent);
            existingMarker.bindTooltip('Drone ' + (drone.drone_id || drone.target_id || 'N/A') + (isCurrent ? ' (NOW)' : ''));

            if (isCurrent) {
                currentDroneMarker = existingMarker;
            }
        }

        /**
         * Center map on vessel (using current CRP position)
         */
        function centerOnVessel() {
            if (vesselPositions.length > 0) {
                // Last position is always the current CRP
                var currentCRP = vesselPositions[vesselPositions.length - 1];
                console.log('Centering on vessel CRP:', currentCRP);
                map.setView(currentCRP, 18);
            } else {
                console.log('No vessel positions available');
            }
        }

        /**
         * Center map on drone (using current position)
         */
        function centerOnDrone() {
            if (dronePositions.length > 0) {
                // Last position is always the current position
                var currentPos = dronePositions[dronePositions.length - 1];
                console.log('Centering on drone:', currentPos);
                map.setView(currentPos, 18);
            } else {
                console.log('No drone positions available');
            }
        }

        /**
         * Fit map to show all data
         */
        function fitAllData() {
            var allPoints = vesselPositions.concat(dronePositions);
            if (allPoints.length > 0) {
                var bounds = L.latLngBounds(allPoints);
                map.fitBounds(bounds, {padding: [50, 50], maxZoom: 15});
            }
        }

        /**
         * Center map on specific coordinates
         * @param {number} lat - Latitude
         * @param {number} lon - Longitude
         * @param {number} zoom - Zoom level
         */
        function centerMap(lat, lon, zoom) {
            console.log('Centering map at:', lat, lon, 'zoom:', zoom);
            map.setView([lat, lon], zoom || 15);
        }

        // Setup QWebChannel communication with Python
        var bridge = null;

        new QWebChannel(qt.webChannelTransport, function(channel) {
            bridge = channel.objects.bridge;
            console.log('QWebChannel bridge connected');

            // Connect to signals from Python
            bridge.vesselDataChanged.connect(function(jsonData) {
                try { updateVesselData(JSON.parse(jsonData)); } catch(e) { console.error('vesselData parse error', e); }
            });

            bridge.droneDataChanged.connect(function(jsonData) {
                try { updateDroneData(JSON.parse(jsonData)); } catch(e) { console.error('droneData parse error', e); }
            });

            bridge.pinsChanged.connect(function(jsonData) {
                console.log('pinsChanged signal received, data length:', jsonData.length);
                try {
                    var data = JSON.parse(jsonData);
                    console.log('Parsed pins:', data.length, 'pins');
                    updatePins(data);
                } catch(e) {
                    console.error('Error parsing pins JSON:', e);
                }
            });

            bridge.customTileLayerChanged.connect(function(url, optionsJson) {
                if (url === "") {
                    // Empty URL means reset to OSM
                    resetToOSM();
                } else {
                    var options = JSON.parse(optionsJson);
                    setCustomTileLayer(url, options);
                }
            });

            // Connect to centerMapRequested signal
            bridge.centerMapRequested.connect(function(lat, lon, zoom) {
                centerMap(lat, lon, zoom);
            });

            // Connect to orthomosaic signals
            bridge.orthomosaicChanged.connect(function(url, boundsJson, opacity) {
                console.log('orthomosaicChanged signal received:', url);
                if (url === "") {
                    removeOrthomosaicLayer();
                } else {
                    var bounds = boundsJson ? JSON.parse(boundsJson) : null;
                    setOrthomosaicLayer(url, bounds, opacity);
                }
            });

            bridge.orthomosaicOpacityChanged.connect(function(opacity) {
                setOrthomosaicOpacity(opacity);
            });

            // Multi-layer orthomosaic signals
            bridge.orthoLayerChanged.connect(function(id, url, boundsJson, opacity, fit) {
                var bounds = boundsJson ? JSON.parse(boundsJson) : null;
                addOrthoLayer(id, url, bounds, opacity, fit);
            });
            bridge.orthoLayerRemoved.connect(function(id) {
                removeOrthoLayer(id);
            });
            bridge.orthoLayerOpacityChanged.connect(function(id, opacity) {
                setOrthoLayerOpacity(id, opacity);
            });
            bridge.orthoLayerVisibilityChanged.connect(function(id, visible) {
                setOrthoLayerVisible(id, visible);
            });

            // Connect to drone trail style signal
            bridge.droneTrailStyleChanged.connect(function(style) {
                setDroneTrailStyle(style);
            });

            // Connect to trail appearance options signal
            bridge.trailOptionsChanged.connect(function(optsJson) {
                setTrailOptions(optsJson);
            });

            // Connect to drone heading signal (from MQTT)
            bridge.droneHeadingChanged.connect(function(heading) {
                updateDroneHeading(heading);
            });

            // Connect to GIS layer signals
            bridge.gisLayerChanged.connect(function(jsonData) {
                try {
                    var layerData = JSON.parse(jsonData);
                    updateGisLayer(layerData);
                } catch(e) {
                    console.error('Error parsing GIS layer JSON:', e);
                }
            });

            bridge.gisLayerRemoved.connect(function(layerId) {
                removeGisLayer(layerId);
            });

            // Connect to live DTM signal
            bridge.dtmChanged.connect(function(dataUri, boundsJson) {
                if (!dataUri) {
                    if (dtmLayer) { map.removeLayer(dtmLayer); dtmLayer = null; }
                } else {
                    setDtmLayer(dataUri, boundsJson);
                }
            });

            // Connect to colorbar signal
            bridge.colorbarsChanged.connect(function(jsonStr) {
                if (!jsonStr) {
                    removeColorbar();
                } else {
                    try {
                        var cb = JSON.parse(jsonStr);
                        setColorbar(cb.vmin, cb.vmax, cb.gradient || '');
                    } catch(e) {
                        console.error('Error parsing colorbar JSON:', e);
                    }
                }
            });

            // ── Clear trail buttons (bottom-left Leaflet controls) ─────────────
            var ClearControl = L.Control.extend({
                initialize: function(label, color, borderColor, cb, opts) {
                    this._label = label; this._color = color;
                    this._border = borderColor; this._cb = cb;
                    L.Control.prototype.initialize.call(this, opts || {position: 'bottomleft'});
                },
                onAdd: function() {
                    var btn = L.DomUtil.create('button');
                    btn.innerHTML = this._label;
                    btn.style.cssText = 'background:#1a1a1a;color:' + this._color +
                        ';border:1px solid ' + this._border +
                        ';padding:3px 9px;cursor:pointer;font-size:11px;border-radius:3px;' +
                        'font-family:sans-serif;margin-bottom:2px;';
                    L.DomEvent.on(btn, 'click', function(e) {
                        L.DomEvent.stopPropagation(e);
                        this._cb();
                    }, this);
                    L.DomEvent.disableClickPropagation(btn);
                    return btn;
                }
            });
            new ClearControl('✕ Vessel', '#4fc3f7', '#4fc3f7',
                function() { bridge.clear_vessel_trail(); }).addTo(map);
            new ClearControl('✕ Blucy', '#ff6b6b', '#ff6b6b',
                function() { bridge.clear_drone_trail(); }).addTo(map);

            // Notify Python that we're ready
            bridge.log_from_js('Map loaded and ready');
        });

        // =====================================================
        // CONTEXT MENU SYSTEM
        // =====================================================

        // Add CSS for context menu
        var contextMenuStyle = document.createElement('style');
        contextMenuStyle.textContent = '.ctx-menu { display:none; position:absolute; z-index:10000; background:#fff; border:1px solid #ccc; border-radius:4px; box-shadow:2px 2px 6px rgba(0,0,0,0.3); min-width:150px; font-family:Arial,sans-serif; font-size:13px; } .ctx-item { padding:8px 12px; cursor:pointer; border-bottom:1px solid #eee; } .ctx-item:last-child { border-bottom:none; } .ctx-item:hover { background:#f0f0f0; } .ctx-item i { width:20px; display:inline-block; }';
        document.head.appendChild(contextMenuStyle);

        // Create context menu container
        var contextMenu = document.createElement('div');
        contextMenu.id = 'map-context-menu';
        contextMenu.className = 'ctx-menu';
        document.body.appendChild(contextMenu);

        var contextMenuLat = 0;
        var contextMenuLon = 0;
        var contextMenuPinId = null;

        function hideContextMenu() {
            contextMenu.style.display = 'none';
            contextMenuPinId = null;
        }

        function createMenuItem(iconClass, iconColor, text, clickHandler) {
            var item = document.createElement('div');
            item.className = 'ctx-item';
            item.innerHTML = '<i class="fa ' + iconClass + '" style="color:' + iconColor + ';"></i> ' + text;
            item.addEventListener('click', clickHandler);
            return item;
        }

        function showMapContextMenu(e) {
            contextMenuLat = e.latlng.lat;
            contextMenuLon = e.latlng.lng;
            contextMenuPinId = null;

            // Store locally for closures
            var clickLat = e.latlng.lat;
            var clickLon = e.latlng.lng;

            // Clear and rebuild menu
            contextMenu.innerHTML = '';
            contextMenu.appendChild(createMenuItem('fa-map-marker', '#e74c3c', 'Aggiungi Pin qui', function() {
                hideContextMenu();
                if (bridge) bridge.on_map_right_click(clickLat, clickLon);
            }));
            contextMenu.appendChild(createMenuItem('fa-crosshairs', '#3498db', 'Centra qui', function() {
                hideContextMenu();
                map.setView([clickLat, clickLon], map.getZoom());
            }));

            // Add separator
            var separator = document.createElement('div');
            separator.style.cssText = 'height:1px; background:#ddd; margin:4px 0;';
            contextMenu.appendChild(separator);

            // Center on vessel (only if vessel data exists)
            if (vesselPositions.length > 0) {
                contextMenu.appendChild(createMenuItem('fa-ship', '#0066cc', 'Centra su Vessel', function() {
                    hideContextMenu();
                    centerOnVessel();
                }));
            }

            // Center on drone (only if drone data exists)
            if (dronePositions.length > 0) {
                contextMenu.appendChild(createMenuItem('fa-helicopter', '#cc0000', 'Centra su Drone', function() {
                    hideContextMenu();
                    centerOnDrone();
                }));
            }

            // Fit all data (only if any data exists)
            if (vesselPositions.length > 0 || dronePositions.length > 0) {
                contextMenu.appendChild(createMenuItem('fa-expand', '#9b59b6', 'Mostra Tutto', function() {
                    hideContextMenu();
                    fitAllData();
                }));
            }

            // Add separator before refresh
            var separator2 = document.createElement('div');
            separator2.style.cssText = 'height:1px; background:#ddd; margin:4px 0;';
            contextMenu.appendChild(separator2);

            contextMenu.appendChild(createMenuItem('fa-refresh', '#27ae60', 'Ricarica Mappa', function() {
                hideContextMenu();
                if (bridge) bridge.on_map_refresh_requested();
            }));

            contextMenu.style.left = e.originalEvent.pageX + 'px';
            contextMenu.style.top = e.originalEvent.pageY + 'px';
            contextMenu.style.display = 'block';
        }

        function showPinContextMenu(e, pinId, lat, lon) {
            contextMenuLat = lat;
            contextMenuLon = lon;
            contextMenuPinId = pinId;

            // Store pinId locally for use in closures (before hideContextMenu resets it)
            var currentPinId = pinId;
            var currentLat = lat;
            var currentLon = lon;

            // Clear and rebuild menu
            contextMenu.innerHTML = '';
            contextMenu.appendChild(createMenuItem('fa-pencil', '#3498db', 'Modifica', function() {
                hideContextMenu();
                if (bridge && currentPinId) bridge.on_pin_edit_requested(currentPinId);
            }));
            contextMenu.appendChild(createMenuItem('fa-trash', '#e74c3c', 'Elimina', function() {
                hideContextMenu();
                if (bridge && currentPinId) bridge.on_pin_delete_requested(currentPinId);
            }));
            contextMenu.appendChild(createMenuItem('fa-crosshairs', '#27ae60', 'Centra', function() {
                hideContextMenu();
                map.setView([currentLat, currentLon], 17);
            }));

            // Get screen position from event
            var x = e.originalEvent ? e.originalEvent.pageX : e.containerPoint.x;
            var y = e.originalEvent ? e.originalEvent.pageY : e.containerPoint.y;
            contextMenu.style.left = x + 'px';
            contextMenu.style.top = y + 'px';
            contextMenu.style.display = 'block';
        }

        // Hide context menu on any click or map move
        document.addEventListener('click', function(e) {
            if (!contextMenu.contains(e.target)) {
                hideContextMenu();
            }
        });
        map.on('movestart', hideContextMenu);
        map.on('zoomstart', hideContextMenu);

        // Right-click handler on map (context menu)
        map.on('contextmenu', function(e) {
            e.originalEvent.preventDefault();
            console.log('Right-click on map at:', e.latlng.lat, e.latlng.lng);
            showMapContextMenu(e);
        });

        console.log('Leaflet map initialized');
    </script>
</body>
</html>
        """
