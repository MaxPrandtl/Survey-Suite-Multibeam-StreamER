"""
Pins Manager Dialog for managing pin files and pins
Accessible from Tools > Manage Pins menu
"""

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QComboBox, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QInputDialog, QFileDialog,
    QGroupBox, QCheckBox, QAbstractItemView, QLabel
)
from PySide6.QtCore import Signal, Qt

from src.data.pins_manager import PinsManager
from src.gui.pin_dialog import PinDialog


def _safe_float(value, default=0.0):
    """Convert a value to float, returning default if conversion fails."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class PinsManagerDialog(QDialog):
    """
    Dialog for managing pin files and their contents.

    Features:
    - Select/create pin files
    - View pins in a table
    - Edit, delete, center on map
    - Export to CSV
    - Toggle pin visibility
    """

    # Signals
    pinsChanged = Signal()  # Emitted when pins are modified
    centerOnPin = Signal(float, float)  # Emitted to center map on a pin
    gisLayerRequested = Signal(str, str)  # layer_id, geojson_str — load polyline on map
    gisLayerRemoved = Signal(str)         # layer_id — remove polyline from map

    def __init__(
        self,
        pins_manager: PinsManager,
        show_pins_on_map: bool = True,
        gis_layers: Optional[dict] = None,
        parent=None
    ):
        """
        Initialize the Pins Manager Dialog.

        Args:
            pins_manager: PinsManager instance for file operations
            show_pins_on_map: Initial state of "show pins" checkbox
            gis_layers: Dict of currently loaded GIS layers {layer_id: name}
            parent: Parent widget
        """
        super().__init__(parent)

        self.pins_manager = pins_manager
        self._show_pins = show_pins_on_map
        self._current_file: Optional[str] = None
        self._gis_layers: dict = dict(gis_layers) if gis_layers else {}  # {layer_id: name}

        self._setup_ui()
        self._connect_signals()
        self._refresh_file_list()
        self._refresh_gis_list()

    def _setup_ui(self):
        """Setup the dialog UI."""
        self.setWindowTitle("Gestione Pin")
        self.setMinimumSize(600, 500)
        self.resize(700, 550)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # === File Selection Group ===
        file_group = QGroupBox("File Pin")
        file_layout = QHBoxLayout(file_group)

        self.file_combo = QComboBox()
        self.file_combo.setMinimumWidth(200)
        file_layout.addWidget(self.file_combo, 1)

        self.new_file_btn = QPushButton("Nuovo File")
        self.new_file_btn.setToolTip("Crea un nuovo file di pin")
        file_layout.addWidget(self.new_file_btn)

        self.delete_file_btn = QPushButton("Elimina File")
        self.delete_file_btn.setToolTip("Elimina il file selezionato")
        file_layout.addWidget(self.delete_file_btn)

        layout.addWidget(file_group)

        # === Pins Table ===
        pins_group = QGroupBox("Pin")
        pins_layout = QVBoxLayout(pins_group)

        self.pins_table = QTableWidget()
        self.pins_table.setColumnCount(5)
        self.pins_table.setHorizontalHeaderLabels([
            "Titolo", "Lat", "Lon", "Profondità", "Timestamp"
        ])
        self.pins_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.pins_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.pins_table.setAlternatingRowColors(True)
        self.pins_table.setSortingEnabled(True)

        # Resize columns
        header = self.pins_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)  # Title stretches
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)

        pins_layout.addWidget(self.pins_table)

        # Pin action buttons
        btn_layout = QHBoxLayout()

        self.edit_btn = QPushButton("Modifica")
        self.edit_btn.setToolTip("Modifica il pin selezionato")
        self.edit_btn.setEnabled(False)
        btn_layout.addWidget(self.edit_btn)

        self.delete_btn = QPushButton("Elimina")
        self.delete_btn.setToolTip("Elimina il pin selezionato")
        self.delete_btn.setEnabled(False)
        btn_layout.addWidget(self.delete_btn)

        self.center_btn = QPushButton("Centra Mappa")
        self.center_btn.setToolTip("Centra la mappa sul pin selezionato")
        self.center_btn.setEnabled(False)
        btn_layout.addWidget(self.center_btn)

        btn_layout.addStretch()

        self.import_shp_btn = QPushButton("Importa SHP")
        self.import_shp_btn.setToolTip("Importa punti da un file Shapefile (.shp) come pin")
        btn_layout.addWidget(self.import_shp_btn)

        self.export_btn = QPushButton("Esporta CSV")
        self.export_btn.setToolTip("Esporta i pin in formato CSV")
        btn_layout.addWidget(self.export_btn)

        pins_layout.addLayout(btn_layout)

        layout.addWidget(pins_group)

        # === GIS Layers Group ===
        gis_group = QGroupBox("Layer GIS (Polilinee)")
        gis_layout = QVBoxLayout(gis_group)

        self.gis_list = QTableWidget()
        self.gis_list.setColumnCount(2)
        self.gis_list.setHorizontalHeaderLabels(["Nome Layer", ""])
        self.gis_list.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.gis_list.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.gis_list.setSelectionMode(QAbstractItemView.NoSelection)
        self.gis_list.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.gis_list.setMaximumHeight(120)
        self.gis_list.verticalHeader().setVisible(False)
        gis_layout.addWidget(self.gis_list)

        gis_btn_layout = QHBoxLayout()
        self.import_polyline_btn = QPushButton("Importa Polyline SHP")
        self.import_polyline_btn.setToolTip("Carica un file Shapefile con polilinee sulla mappa")
        gis_btn_layout.addStretch()
        gis_btn_layout.addWidget(self.import_polyline_btn)
        gis_layout.addLayout(gis_btn_layout)

        layout.addWidget(gis_group)

        # === Options ===
        options_layout = QHBoxLayout()

        self.show_pins_check = QCheckBox("Mostra pin sulla mappa")
        self.show_pins_check.setChecked(self._show_pins)
        options_layout.addWidget(self.show_pins_check)

        options_layout.addStretch()

        # Pin count label
        self.pin_count_label = QLabel("0 pin")
        options_layout.addWidget(self.pin_count_label)

        layout.addLayout(options_layout)

        # === Close Button ===
        close_btn = QPushButton("Chiudi")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)

    def _connect_signals(self):
        """Connect widget signals to slots."""
        self.file_combo.currentTextChanged.connect(self._on_file_changed)
        self.new_file_btn.clicked.connect(self._on_new_file)
        self.delete_file_btn.clicked.connect(self._on_delete_file)

        self.pins_table.itemSelectionChanged.connect(self._on_selection_changed)
        self.pins_table.doubleClicked.connect(self._on_edit_pin)

        self.edit_btn.clicked.connect(self._on_edit_pin)
        self.delete_btn.clicked.connect(self._on_delete_pin)
        self.center_btn.clicked.connect(self._on_center_on_pin)
        self.import_shp_btn.clicked.connect(self._on_import_shapefile)
        self.export_btn.clicked.connect(self._on_export_csv)
        self.import_polyline_btn.clicked.connect(self._on_import_polyline_shapefile)

        self.show_pins_check.stateChanged.connect(self._on_show_pins_changed)

    def _refresh_file_list(self):
        """Refresh the file combo box."""
        self.file_combo.blockSignals(True)

        current = self.file_combo.currentText()
        self.file_combo.clear()

        files = self.pins_manager.list_pin_files()
        if files:
            self.file_combo.addItems(files)

            # Try to restore previous selection
            if current and current in files:
                self.file_combo.setCurrentText(current)
            elif self.pins_manager.get_current_file() in files:
                self.file_combo.setCurrentText(self.pins_manager.get_current_file())

        self.file_combo.blockSignals(False)

        # Update delete button state
        self.delete_file_btn.setEnabled(len(files) > 0)

        # Trigger file changed to load pins
        self._on_file_changed(self.file_combo.currentText())

    def _refresh_pins_table(self):
        """Refresh the pins table with current file's pins."""
        self.pins_table.setRowCount(0)

        if not self._current_file:
            self.pin_count_label.setText("0 pin")
            return

        pins = self.pins_manager.get_all_pins(self._current_file)

        self.pins_table.setRowCount(len(pins))

        for row, pin in enumerate(pins):
            # Store pin ID in first column's data
            title_item = QTableWidgetItem(pin.get("title", ""))
            title_item.setData(Qt.UserRole, pin.get("id"))
            self.pins_table.setItem(row, 0, title_item)

            lat_item = QTableWidgetItem(f"{pin.get('lat', 0):.6f}")
            lat_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.pins_table.setItem(row, 1, lat_item)

            lon_item = QTableWidgetItem(f"{pin.get('lon', 0):.6f}")
            lon_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.pins_table.setItem(row, 2, lon_item)

            depth = pin.get("depth")
            depth_text = f"{depth} m" if depth is not None else "-"
            depth_item = QTableWidgetItem(depth_text)
            depth_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.pins_table.setItem(row, 3, depth_item)

            timestamp = pin.get("timestamp", "")
            if timestamp and len(timestamp) > 19:
                timestamp = timestamp[:19].replace("T", " ")
            ts_item = QTableWidgetItem(timestamp)
            self.pins_table.setItem(row, 4, ts_item)

        self.pin_count_label.setText(f"{len(pins)} pin")

    def _get_selected_pin_id(self) -> Optional[str]:
        """Get the ID of the currently selected pin."""
        rows = self.pins_table.selectionModel().selectedRows()
        if not rows:
            return None

        row = rows[0].row()
        item = self.pins_table.item(row, 0)
        if item:
            return item.data(Qt.UserRole)
        return None

    def _on_file_changed(self, filename: str):
        """Handle file selection change."""
        self._current_file = filename if filename else None
        if self._current_file:
            self.pins_manager.set_current_file(self._current_file)
        self._refresh_pins_table()
        self.pinsChanged.emit()

    def _on_new_file(self):
        """Create a new pin file."""
        name, ok = QInputDialog.getText(
            self,
            "Nuovo File Pin",
            "Nome del file:",
            text=f"pins_{self._get_date_string()}"
        )

        if ok and name:
            filename = self.pins_manager.create_new_file(name)
            if filename:
                self._refresh_file_list()
                self.file_combo.setCurrentText(filename)
            else:
                QMessageBox.warning(
                    self,
                    "Errore",
                    "Impossibile creare il file."
                )

    def _on_delete_file(self):
        """Delete the current pin file."""
        if not self._current_file:
            return

        reply = QMessageBox.question(
            self,
            "Conferma Eliminazione",
            f"Eliminare il file '{self._current_file}' e tutti i suoi pin?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            if self.pins_manager.delete_file(self._current_file):
                self._current_file = None
                self._refresh_file_list()
                self.pinsChanged.emit()
            else:
                QMessageBox.warning(
                    self,
                    "Errore",
                    "Impossibile eliminare il file."
                )

    def _on_selection_changed(self):
        """Handle table selection change."""
        has_selection = len(self.pins_table.selectionModel().selectedRows()) > 0
        self.edit_btn.setEnabled(has_selection)
        self.delete_btn.setEnabled(has_selection)
        self.center_btn.setEnabled(has_selection)

    def _on_edit_pin(self):
        """Edit the selected pin."""
        pin_id = self._get_selected_pin_id()
        if not pin_id or not self._current_file:
            return

        pin = self.pins_manager.get_pin_by_id(self._current_file, pin_id)
        if not pin:
            return

        dialog = PinDialog(
            lat=pin.get("lat", 0),
            lon=pin.get("lon", 0),
            parent=self,
            existing_pin=pin
        )

        if dialog.exec():
            pin_data = dialog.get_pin_data()
            if self.pins_manager.update_pin(self._current_file, pin_id, pin_data):
                self._refresh_pins_table()
                self.pinsChanged.emit()

    def _on_delete_pin(self):
        """Delete the selected pin."""
        pin_id = self._get_selected_pin_id()
        if not pin_id or not self._current_file:
            return

        reply = QMessageBox.question(
            self,
            "Conferma Eliminazione",
            "Eliminare il pin selezionato?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            if self.pins_manager.delete_pin(self._current_file, pin_id):
                self._refresh_pins_table()
                self.pinsChanged.emit()

    def _on_center_on_pin(self):
        """Center the map on the selected pin."""
        pin_id = self._get_selected_pin_id()
        if not pin_id or not self._current_file:
            return

        pin = self.pins_manager.get_pin_by_id(self._current_file, pin_id)
        if pin:
            self.centerOnPin.emit(pin.get("lat", 0), pin.get("lon", 0))

    def _on_export_csv(self):
        """Export pins to CSV."""
        if not self._current_file:
            QMessageBox.information(
                self,
                "Esporta CSV",
                "Nessun file pin selezionato."
            )
            return

        # Get default filename
        default_name = Path(self._current_file).stem + ".csv"

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Esporta Pin in CSV",
            default_name,
            "CSV Files (*.csv);;All Files (*)"
        )

        if file_path:
            if self.pins_manager.export_to_csv(self._current_file, Path(file_path)):
                QMessageBox.information(
                    self,
                    "Esporta CSV",
                    f"Pin esportati con successo in:\n{file_path}"
                )
            else:
                QMessageBox.warning(
                    self,
                    "Errore",
                    "Impossibile esportare i pin."
                )

    def _on_import_shapefile(self):
        """Import points from a Shapefile as pins."""
        if not self._current_file:
            QMessageBox.warning(self, "Importa SHP", "Seleziona o crea prima un file pin.")
            return

        file_path, _ = QFileDialog.getOpenFileName(
            self, "Importa da Shapefile", "", "Shapefiles (*.shp);;All Files (*)"
        )
        if not file_path:
            return

        # Read shapefile to preview
        try:
            import shapefile as pyshp
        except ImportError:
            QMessageBox.critical(self, "Errore", "Libreria pyshp non trovata.\nInstalla con: pip install pyshp")
            return

        try:
            sf = pyshp.Reader(file_path)
            shape_type = sf.shapeTypeName
            n_records = len(sf)
        except Exception as e:
            QMessageBox.critical(self, "Errore", f"Impossibile leggere il file:\n{e}")
            return

        if 'POINT' not in shape_type.upper():
            QMessageBox.warning(
                self, "Tipo non supportato",
                f"Il file contiene geometrie di tipo '{shape_type}'.\n"
                "Solo i file POINT possono essere importati come pin."
            )
            return

        # Show style picker dialog
        from PySide6.QtWidgets import QDialog, QFormLayout, QComboBox, QDialogButtonBox, QGroupBox
        from src.gui.pin_dialog import PIN_COLORS, PIN_ICONS

        style_dlg = QDialog(self)
        style_dlg.setWindowTitle("Stile Pin — Importa SHP")
        style_dlg.setMinimumWidth(320)
        dlg_layout = QVBoxLayout(style_dlg)

        info_label = QLabel(
            f"File: <b>{Path(file_path).name}</b><br>"
            f"Punti da importare: <b>{n_records}</b>"
        )
        info_label.setTextFormat(Qt.RichText)
        dlg_layout.addWidget(info_label)

        form = QFormLayout()

        color_combo = QComboBox()
        for display, value in PIN_COLORS.items():
            color_combo.addItem(display, value)
        form.addRow("Colore:", color_combo)

        icon_combo = QComboBox()
        for display, value in PIN_ICONS.items():
            icon_combo.addItem(display, value)
        form.addRow("Icona:", icon_combo)

        from PySide6.QtWidgets import QCheckBox as _QCB
        label_check = _QCB("Mostra etichetta sulla mappa")
        label_check.setChecked(True)
        form.addRow("Etichetta:", label_check)

        dlg_layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(style_dlg.accept)
        buttons.rejected.connect(style_dlg.reject)
        dlg_layout.addWidget(buttons)

        if style_dlg.exec() != QDialog.Accepted:
            return

        chosen_color = color_combo.currentData()
        chosen_icon = icon_combo.currentData()
        chosen_label = label_check.isChecked()

        # Convert coordinates to WGS84
        try:
            from pyproj import Transformer, CRS as ProjCRS
            prj_path = file_path.replace('.shp', '.prj')
            transformer = None
            try:
                with open(prj_path, 'r') as pf:
                    prj_text = pf.read()
                src_crs = ProjCRS.from_wkt(prj_text)
                if src_crs.to_epsg() != 4326:
                    transformer = Transformer.from_crs(src_crs, ProjCRS.from_epsg(4326), always_xy=True)
            except Exception:
                pass  # No .prj or unparseable → assume WGS84
        except ImportError:
            transformer = None

        # Detect label field
        field_names = [f[0] for f in sf.fields[1:]]
        label_field = next(
            (f for f in field_names if f.lower() in ('label', 'name', 'nome', 'titolo')),
            field_names[0] if field_names else None
        )

        added = 0
        skipped = 0
        for shape_rec in sf.shapeRecords():
            try:
                if not shape_rec.shape.points:
                    skipped += 1
                    continue
                x, y = shape_rec.shape.points[0]

                if transformer:
                    lon, lat = transformer.transform(x, y)
                else:
                    lon, lat = x, y

                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    skipped += 1
                    continue

                rec = dict(zip(field_names, shape_rec.record))
                title = str(rec.get(label_field, f"Pin {added + 1}")).strip() if label_field else f"Pin {added + 1}"

                # Extra fields → notes
                note_parts = [f"{k}: {v}" for k, v in rec.items()
                              if k != label_field and v is not None and str(v).strip()]
                notes = "\n".join(note_parts)

                pin = {
                    "title": title,
                    "lat": round(lat, 7),
                    "lon": round(lon, 7),
                    "notes": notes,
                    "depth": None,
                    "style": {
                        "color": chosen_color,
                        "icon": chosen_icon,
                        "labelVisible": chosen_label
                    }
                }
                if self.pins_manager.add_pin(self._current_file, pin):
                    added += 1
            except Exception:
                skipped += 1

        self._refresh_pins_table()
        self.pinsChanged.emit()

        msg = f"Importati {added} pin da '{Path(file_path).name}'."
        if skipped:
            msg += f"\n({skipped} punti ignorati per errori di coordinata)"
        QMessageBox.information(self, "Import completato", msg)

    def _refresh_gis_list(self):
        """Refresh the GIS layers table."""
        from PySide6.QtWidgets import QPushButton as _QPB
        self.gis_list.setRowCount(0)
        for layer_id, layer_name in self._gis_layers.items():
            row = self.gis_list.rowCount()
            self.gis_list.insertRow(row)
            name_item = QTableWidgetItem(layer_name)
            name_item.setData(Qt.UserRole, layer_id)
            self.gis_list.setItem(row, 0, name_item)

            remove_btn = _QPB("Rimuovi")
            remove_btn.setFixedWidth(70)
            # Capture layer_id in closure
            def make_remove(lid):
                return lambda: self._on_remove_gis_layer(lid)
            remove_btn.clicked.connect(make_remove(layer_id))
            self.gis_list.setCellWidget(row, 1, remove_btn)

    def _on_import_polyline_shapefile(self):
        """Import polylines from a Shapefile as a GIS map layer."""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Importa Polilinee da Shapefile", "", "Shapefiles (*.shp);;All Files (*)"
        )
        if not file_path:
            return

        try:
            import shapefile as pyshp
        except ImportError:
            QMessageBox.critical(self, "Errore", "Libreria pyshp non trovata.\nInstalla con: pip install pyshp")
            return

        try:
            sf = pyshp.Reader(file_path)
            shape_type = sf.shapeTypeName
            n_records = len(sf)
        except Exception as e:
            QMessageBox.critical(self, "Errore", f"Impossibile leggere il file:\n{e}")
            return

        if 'LINE' not in shape_type.upper():
            QMessageBox.warning(
                self, "Tipo non supportato",
                f"Il file contiene geometrie di tipo '{shape_type}'.\n"
                "Solo i file POLYLINE possono essere importati come layer."
            )
            return

        # Setup CRS transformer
        try:
            from pyproj import Transformer, CRS as ProjCRS
            prj_path = file_path.replace('.shp', '.prj')
            transformer = None
            try:
                with open(prj_path, 'r') as pf:
                    prj_text = pf.read()
                src_crs = ProjCRS.from_wkt(prj_text)
                if src_crs.to_epsg() != 4326:
                    transformer = Transformer.from_crs(src_crs, ProjCRS.from_epsg(4326), always_xy=True)
            except Exception:
                pass  # Assume WGS84 if no .prj
        except ImportError:
            transformer = None

        # Convert shapefile to GeoJSON — detect elevation field and optional positive-elevation filter
        try:
            import json
            import re
            field_names = [f[0] for f in sf.fields[1:]]

            # Detect elevation field name (same logic as the JS side)
            elev_pref  = ['ELEV','elev','ELEVATION','elevation','Z','z','HEIGHT','height','DEPTH','depth','CONTOUR','contour']
            skip_names = ['ID','id','FID','fid','OBJECTID','objectid','OID','oid']
            elev_field = None
            if len(sf) > 0:
                sample = sf.shapeRecords()[0].record
                for name in elev_pref:
                    if name in field_names:
                        idx = field_names.index(name)
                        try:
                            float(sample[idx])
                            elev_field = name
                            break
                        except (TypeError, ValueError):
                            pass
                if elev_field is None:
                    for name in field_names:
                        if name not in skip_names:
                            idx = field_names.index(name)
                            try:
                                float(sample[idx])
                                elev_field = name
                                break
                            except (TypeError, ValueError):
                                pass

            # Ask user whether to filter out positive-elevation features (land)
            elev_threshold = None
            if elev_field is not None:
                all_records = sf.shapeRecords()
                idx = field_names.index(elev_field)
                pos_count = sum(1 for r in all_records
                                if _safe_float(r.record[idx], None) is not None
                                and _safe_float(r.record[idx]) > 0)
                if pos_count > 0:
                    from PySide6.QtWidgets import QMessageBox as _QMB
                    ans = _QMB.question(
                        self,
                        "Filtra isoipse terrestri",
                        f"Trovate {pos_count} isoipse con {elev_field} > 0 (area terrestre).\n"
                        "Escluderle dall'importazione per migliorare le prestazioni?",
                        _QMB.Yes | _QMB.No,
                        _QMB.Yes,
                    )
                    if ans == _QMB.Yes:
                        elev_threshold = 0.0  # exclude features where ELEV > 0

            features = []
            for sr in sf.shapeRecords():
                # Apply elevation filter if requested
                if elev_threshold is not None and elev_field is not None:
                    idx = field_names.index(elev_field)
                    val = _safe_float(sr.record[idx], None)
                    if val is not None and val > elev_threshold:
                        continue

                parts = list(sr.shape.parts) + [len(sr.shape.points)]
                lines = []
                for i in range(len(parts) - 1):
                    pts = sr.shape.points[parts[i]:parts[i + 1]]
                    line = []
                    for p in pts:
                        if transformer:
                            lon, lat = transformer.transform(p[0], p[1])
                        else:
                            lon, lat = p[0], p[1]
                        line.append([lon, lat])
                    if line:
                        lines.append(line)

                if not lines:
                    continue

                geom = ({"type": "LineString", "coordinates": lines[0]}
                        if len(lines) == 1
                        else {"type": "MultiLineString", "coordinates": lines})

                props = {}
                for j, name in enumerate(field_names):
                    val = sr.record[j]
                    if isinstance(val, bytes):
                        val = val.decode('utf-8', errors='replace').strip()
                    props[name] = val

                features.append({"type": "Feature", "geometry": geom, "properties": props})

            geojson_str = json.dumps({"type": "FeatureCollection", "features": features})
        except Exception as e:
            QMessageBox.critical(self, "Errore", f"Errore nella conversione GeoJSON:\n{e}")
            return

        layer_name = Path(file_path).stem
        layer_id = re.sub(r'[^a-zA-Z0-9_]', '_', layer_name)

        self._gis_layers[layer_id] = layer_name
        self._refresh_gis_list()
        self.gisLayerRequested.emit(layer_id, geojson_str)

        QMessageBox.information(
            self, "Layer Importato",
            f"Layer '{layer_name}' caricato sulla mappa\n({n_records} polilinee)."
        )

    def _on_remove_gis_layer(self, layer_id: str):
        """Remove a GIS layer from the map and the list."""
        if layer_id in self._gis_layers:
            del self._gis_layers[layer_id]
        self._refresh_gis_list()
        self.gisLayerRemoved.emit(layer_id)

    def get_gis_layers(self) -> dict:
        """Return current GIS layers dict {layer_id: name}."""
        return dict(self._gis_layers)

    def _on_show_pins_changed(self, state):
        """Handle show pins checkbox change."""
        # Read the checkbox directly: in PySide6 6.x `state` is an int and
        # `state == Qt.Checked` (an enum) is always False, which silently
        # disabled the "show pins" toggle.
        self._show_pins = self.show_pins_check.isChecked()
        self.pinsChanged.emit()

    def _get_date_string(self) -> str:
        """Get current date as string for default filename."""
        from datetime import datetime
        return datetime.now().strftime("%Y%m%d")

    def get_show_pins(self) -> bool:
        """Get current state of show pins checkbox."""
        return self._show_pins

    def get_current_file(self) -> Optional[str]:
        """Get the currently selected file."""
        return self._current_file

    def set_current_file(self, filename: str):
        """Set the current file programmatically."""
        if filename in [self.file_combo.itemText(i) for i in range(self.file_combo.count())]:
            self.file_combo.setCurrentText(filename)
