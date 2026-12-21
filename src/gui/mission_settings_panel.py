"""
Mission Settings Panel — tab "Missioni" inside SettingsDialog.

Layout:
  [Cartella missioni]  — folder picker
  [Missione corrente]  — combo + Attiva + details of selected project
  [+ Crea nuova missione]  — button → opens NewMissionDialog

Signals:
  missionActivated(str): emitted with project_dir path when a mission
                         is created or selected as current.
"""

from pathlib import Path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QGroupBox, QLabel, QLineEdit, QComboBox,
    QPushButton, QFileDialog, QMessageBox, QFrame, QSpinBox,
)
from PySide6.QtCore import Signal, Qt

from src.core.settings_manager import SettingsManager
from src.data.mission_manager import MissionManager, MissionProject


class MissionSettingsPanel(QWidget):
    """
    Panel with mission management controls for the Settings → Missioni tab.

    Signals:
        missionActivated(str): project directory path of the activated mission.
    """

    missionActivated = Signal(str)
    projectConfigChanged = Signal(str)   # project_dir — e.g. split size edited

    def __init__(self, settings_manager: SettingsManager, parent=None):
        super().__init__(parent)
        self._settings = settings_manager
        self._build_ui()

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(10, 10, 10, 10)

        layout.addWidget(self._build_folder_group())
        layout.addWidget(self._build_current_group())
        layout.addStretch()
        layout.addWidget(self._build_create_btn())

    def _build_folder_group(self) -> QGroupBox:
        grp = QGroupBox("Cartella missioni")
        row = QHBoxLayout(grp)
        row.setContentsMargins(8, 12, 8, 8)

        self._folder_edit = QLineEdit()
        self._folder_edit.setPlaceholderText("C:/Missions")
        self._folder_edit.textChanged.connect(self._refresh_project_list)

        browse = QPushButton("…")
        browse.setFixedWidth(32)
        browse.clicked.connect(self._browse_folder)

        row.addWidget(self._folder_edit)
        row.addWidget(browse)
        return grp

    def _build_current_group(self) -> QGroupBox:
        grp = QGroupBox("Missione corrente")
        layout = QVBoxLayout(grp)
        layout.setContentsMargins(8, 12, 8, 8)
        layout.setSpacing(8)

        # Combo + Attiva row
        sel_row = QHBoxLayout()
        self._project_combo = QComboBox()
        self._project_combo.setPlaceholderText("— seleziona progetto —")
        self._project_combo.currentTextChanged.connect(self._on_combo_changed)

        self._btn_activate = QPushButton("Attiva")
        self._btn_activate.setFixedWidth(70)
        self._btn_activate.clicked.connect(self._on_activate)

        sel_row.addWidget(self._project_combo, 1)
        sel_row.addWidget(self._btn_activate)
        layout.addLayout(sel_row)

        # Separator
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(line)

        # Details form (shown when project is selected)
        self._details_form = QFormLayout()
        self._details_form.setVerticalSpacing(4)
        self._details_form.setHorizontalSpacing(10)

        def _val_lbl():
            l = QLabel("—")
            return l

        self._det_name     = _val_lbl()
        self._det_operator = _val_lbl()
        self._det_created  = _val_lbl()
        self._det_la       = _val_lbl()
        self._det_recs     = _val_lbl()

        for label, widget in [
            ("Nome:",          self._det_name),
            ("Operatore:",     self._det_operator),
            ("Creato il:",     self._det_created),
            ("Lever arms:",    self._det_la),
            ("Sessioni rec.:", self._det_recs),
        ]:
            lbl = QLabel(label)
            lbl.setStyleSheet("QLabel { font-size: 11px; }")
            widget.setStyleSheet("QLabel { font-size: 11px; }")
            self._details_form.addRow(lbl, widget)

        # Editable auto-split size (no single part file exceeds this)
        self._spin_maxsize = QSpinBox()
        self._spin_maxsize.setRange(100, 102400)   # 100 MB … 100 GB
        self._spin_maxsize.setSingleStep(256)
        self._spin_maxsize.setSuffix(" MB")
        self._spin_maxsize.setEnabled(False)
        self._spin_maxsize.setToolTip(
            "Dimensione massima per file di una parte. Al raggiungimento, raw/h5/wc\n"
            "rollano insieme a una nuova parte. Per la water column (~70 MB/s) alza il valore."
        )
        self._btn_apply_maxsize = QPushButton("Applica")
        self._btn_apply_maxsize.setEnabled(False)
        self._btn_apply_maxsize.clicked.connect(self._on_apply_maxsize)
        ms_row = QHBoxLayout()
        ms_row.setContentsMargins(0, 0, 0, 0)
        ms_row.addWidget(self._spin_maxsize)
        ms_row.addWidget(self._btn_apply_maxsize)
        ms_container = QWidget()
        ms_container.setLayout(ms_row)
        ms_lbl = QLabel("Dim. split:")
        ms_lbl.setStyleSheet("QLabel { font-size: 11px; }")
        self._details_form.insertRow(4, ms_lbl, ms_container)

        layout.addLayout(self._details_form)

        # Modify lever arms button
        self._btn_edit_la = QPushButton("Modifica Lever Arms…")
        self._btn_edit_la.setEnabled(False)
        self._btn_edit_la.clicked.connect(self._on_edit_lever_arms)
        layout.addWidget(self._btn_edit_la)

        return grp

    def _build_create_btn(self) -> QPushButton:
        btn = QPushButton("+ Crea nuova missione")
        btn.setStyleSheet(
            "QPushButton { font-size: 12px; padding: 6px 12px; background: #2a4a2a; "
            "color: #88dd88; border: 1px solid #448844; border-radius: 4px; }"
            "QPushButton:hover { background: #336633; }"
        )
        btn.clicked.connect(self._on_create_new)
        return btn

    # ── Population ─────────────────────────────────────────────────────────────

    def load_from_settings(self) -> None:
        """Called by SettingsDialog.showEvent — refresh folder, list and re-select active project."""
        folder = self._settings.get("missions", "folder", default="C:/Missions")
        active = self._settings.get("missions", "active_project", default="")

        self._folder_edit.blockSignals(True)
        self._folder_edit.setText(folder)
        self._folder_edit.blockSignals(False)

        self._refresh_project_list()

        if active:
            idx = self._project_combo.findText(active)
            if idx >= 0:
                self._project_combo.setCurrentIndex(idx)
                # _on_combo_changed fires automatically and populates details

    def _refresh_project_list(self) -> None:
        folder = self._folder_edit.text().strip()
        self._project_combo.blockSignals(True)
        self._project_combo.clear()
        if folder:
            root = Path(folder)
            if root.is_dir():
                projects = sorted(
                    p.name for p in root.iterdir()
                    if p.is_dir() and (p / "project.json").exists()
                )
                self._project_combo.addItems(projects)
        self._project_combo.blockSignals(False)
        self._clear_details()

    def _populate_details(self, name: str) -> None:
        """Fill the details form from a project name (reads project.json)."""
        folder = self._folder_edit.text().strip()
        if not folder or not name:
            self._clear_details()
            return
        project_dir = Path(folder) / name
        if not (project_dir / "project.json").exists():
            self._clear_details()
            return
        try:
            mm = MissionManager(folder)
            proj = mm.load_project(project_dir)
            la = proj.lever_arms
            recs = len(proj.list_recordings())
            self._det_name.setText(proj.name)
            self._det_operator.setText(proj.operator or "—")
            self._det_created.setText(proj.created[:10] if proj.created else "—")
            self._det_la.setText(f"X={la.x_m:.3f}  Y={la.y_m:.3f}  Z={la.z_m:.3f} m")
            self._det_recs.setText(str(recs))
            self._spin_maxsize.blockSignals(True)
            self._spin_maxsize.setValue(int(proj.max_size_mb))
            self._spin_maxsize.blockSignals(False)
            self._spin_maxsize.setEnabled(True)
            self._btn_apply_maxsize.setEnabled(True)
            self._btn_edit_la.setEnabled(True)
        except Exception as e:
            self._clear_details()
            print(f"[MissionSettingsPanel] Could not load project details: {e}")

    def _clear_details(self) -> None:
        for w in (self._det_name, self._det_operator, self._det_created,
                  self._det_la, self._det_recs):
            w.setText("—")
        self._btn_edit_la.setEnabled(False)
        self._spin_maxsize.setEnabled(False)
        self._btn_apply_maxsize.setEnabled(False)

    # ── Slots ──────────────────────────────────────────────────────────────────

    def _browse_folder(self) -> None:
        current = self._folder_edit.text() or "C:/"
        folder = QFileDialog.getExistingDirectory(self, "Seleziona cartella missioni", current)
        if folder:
            self._folder_edit.setText(folder)
            self._settings.set("missions", "folder", value=folder)
            self._settings.save_settings()

    def _on_combo_changed(self, name: str) -> None:
        self._populate_details(name)

    def _on_activate(self) -> None:
        name = self._project_combo.currentText()
        if not name:
            QMessageBox.warning(self, "Nessun progetto", "Seleziona un progetto dalla lista.")
            return
        folder = self._folder_edit.text().strip()
        project_dir = Path(folder) / name
        if not (project_dir / "project.json").exists():
            QMessageBox.warning(self, "Errore", f"project.json non trovato:\n{project_dir}")
            return
        self._settings.set("missions", "folder", value=folder)
        self._settings.save_settings()
        self.missionActivated.emit(str(project_dir))

    def _on_edit_lever_arms(self) -> None:
        name = self._project_combo.currentText()
        if not name:
            return
        folder = self._folder_edit.text().strip()
        project_dir = Path(folder) / name
        try:
            mm = MissionManager(folder)
            proj = mm.load_project(project_dir)
        except Exception as e:
            QMessageBox.critical(self, "Errore", str(e))
            return

        from src.gui.new_mission_dialog import NewMissionDialog
        dlg = NewMissionDialog(self._settings, active_project=proj, parent=self)
        if dlg.exec():
            mm.set_active_project(proj)
            updated = mm.update_lever_arms(dlg.lever_arms())
            QMessageBox.information(
                self, "Lever Arms aggiornati",
                f"Lever arms aggiornati in project.json + {updated} file HDF5."
            )
            self._populate_details(name)

    def _on_apply_maxsize(self) -> None:
        name = self._project_combo.currentText()
        if not name:
            return
        folder = self._folder_edit.text().strip()
        project_dir = Path(folder) / name
        try:
            mm = MissionManager(folder)
            proj = mm.load_project(project_dir)
            proj.set_max_size_mb(self._spin_maxsize.value())
            proj.save()
        except Exception as e:
            QMessageBox.critical(self, "Errore", str(e))
            return
        # Notify the app so the active recording picks up the new threshold live.
        self.projectConfigChanged.emit(str(project_dir))
        QMessageBox.information(
            self, "Dimensione split aggiornata",
            f"Soglia impostata a {self._spin_maxsize.value()} MB per '{name}'.\n"
            "Nessun file di una parte supererà questa dimensione."
        )

    def _on_create_new(self) -> None:
        from src.gui.new_mission_dialog import NewMissionDialog
        dlg = NewMissionDialog(self._settings, active_project=None, parent=self)
        if not dlg.exec():
            return

        params = dlg.project_params()
        folder = dlg.missions_folder()

        project_dir = Path(folder) / params["name"]
        if project_dir.exists():
            QMessageBox.warning(
                self, "Progetto esistente",
                f"Il progetto '{params['name']}' esiste già.\n"
                "Selezionalo dalla lista e premi Attiva."
            )
            self._refresh_project_list()
            idx = self._project_combo.findText(params["name"])
            if idx >= 0:
                self._project_combo.setCurrentIndex(idx)
            return

        mm = MissionManager(folder)
        project = mm.create_project(**params)

        self._settings.set("missions", "folder", value=folder)
        self._settings.save_settings()
        self._folder_edit.blockSignals(True)
        self._folder_edit.setText(folder)
        self._folder_edit.blockSignals(False)
        self._refresh_project_list()

        idx = self._project_combo.findText(project.name)
        if idx >= 0:
            self._project_combo.setCurrentIndex(idx)

        self.missionActivated.emit(str(project.project_dir))
