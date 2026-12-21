"""
New Mission Dialog — create a new project or edit lever arms of the active project.

Usage:
    # Create new project
    dlg = NewMissionDialog(settings_manager, parent=self)
    if dlg.exec():
        project = mission_manager.create_project(**dlg.project_params())
        mission_manager.set_active_project(project)

    # Edit lever arms on active project
    dlg = NewMissionDialog(settings_manager, active_project=project, parent=self)
    if dlg.exec():
        mission_manager.update_lever_arms(dlg.lever_arms())
"""

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QGroupBox, QLabel, QLineEdit, QSpinBox, QDoubleSpinBox,
    QPushButton, QDialogButtonBox, QFileDialog, QMessageBox,
)
from PySide6.QtCore import Qt

from src.core.settings_manager import SettingsManager
from src.data.mission_manager import LeverArms, MissionProject


class NewMissionDialog(QDialog):
    """
    Dialog for creating a new mission project or editing its lever arms.

    In create mode  (active_project=None): shows all fields.
    In edit mode    (active_project set):  shows only lever arms.
    """

    def __init__(
        self,
        settings_manager: SettingsManager,
        active_project: "MissionProject | None" = None,
        parent=None,
    ):
        super().__init__(parent)
        self._settings = settings_manager
        self._edit_mode = active_project is not None
        self._project = active_project

        if self._edit_mode:
            self.setWindowTitle("Modifica Lever Arms")
        else:
            self.setWindowTitle("Nuova Missione")

        self.resize(420, self._edit_mode and 220 or 480)
        self._build_ui()
        self._populate()

    # ── UI construction ────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(14, 14, 14, 14)

        if not self._edit_mode:
            layout.addWidget(self._build_project_group())

        layout.addWidget(self._build_lever_arms_group())

        if not self._edit_mode:
            layout.addWidget(self._build_recording_group())

        # Buttons
        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_box.accepted.connect(self._on_ok)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _build_project_group(self) -> QGroupBox:
        grp = QGroupBox("Progetto")
        form = QFormLayout(grp)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)

        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("es. Elba_Ottobre_2026")
        form.addRow("Nome progetto *", self._name_edit)

        self._operator_edit = QLineEdit()
        self._operator_edit.setPlaceholderText("es. Nome Operatore")
        form.addRow("Operatore", self._operator_edit)

        # Missions folder row
        folder_row = QHBoxLayout()
        self._folder_edit = QLineEdit()
        self._folder_edit.setReadOnly(False)
        browse_btn = QPushButton("…")
        browse_btn.setFixedWidth(32)
        browse_btn.clicked.connect(self._browse_folder)
        folder_row.addWidget(self._folder_edit)
        folder_row.addWidget(browse_btn)
        form.addRow("Cartella missioni *", folder_row)

        return grp

    def _build_lever_arms_group(self) -> QGroupBox:
        grp = QGroupBox("Lever Arms (m)  —  trasduttore relativo al Phins")
        form = QFormLayout(grp)

        def _spin() -> QDoubleSpinBox:
            s = QDoubleSpinBox()
            s.setRange(-100.0, 100.0)
            s.setDecimals(3)
            s.setSingleStep(0.01)
            s.setSuffix(" m")
            return s

        self._la_x = _spin()
        self._la_y = _spin()
        self._la_z = _spin()
        form.addRow("X (avanti +)", self._la_x)
        form.addRow("Y (dritta +)", self._la_y)
        form.addRow("Z (giù +)", self._la_z)

        return grp

    def _build_recording_group(self) -> QGroupBox:
        grp = QGroupBox("Registrazione")
        form = QFormLayout(grp)

        self._max_size_spin = QSpinBox()
        self._max_size_spin.setRange(100, 8192)
        self._max_size_spin.setSingleStep(128)
        self._max_size_spin.setSuffix(" MB")
        self._max_size_spin.setValue(1024)
        form.addRow("Dimensione max per file", self._max_size_spin)

        return grp

    # ── Population ─────────────────────────────────────────────────────────────

    def _populate(self) -> None:
        if not self._edit_mode:
            folder = self._settings.get("missions", "folder", default="C:/Missions")
            self._folder_edit.setText(str(folder))

        if self._project is not None:
            la = self._project.lever_arms
            self._la_x.setValue(la.x_m)
            self._la_y.setValue(la.y_m)
            self._la_z.setValue(la.z_m)

    # ── Slots ──────────────────────────────────────────────────────────────────

    def _browse_folder(self) -> None:
        current = self._folder_edit.text() or "C:/"
        folder = QFileDialog.getExistingDirectory(self, "Seleziona cartella missioni", current)
        if folder:
            self._folder_edit.setText(folder)

    def _on_ok(self) -> None:
        if not self._edit_mode:
            name = self._name_edit.text().strip()
            folder = self._folder_edit.text().strip()
            if not name:
                QMessageBox.warning(self, "Campo mancante", "Inserisci il nome del progetto.")
                return
            if not folder:
                QMessageBox.warning(self, "Campo mancante", "Seleziona la cartella missioni.")
                return
            # Persist chosen folder as new default
            self._settings.set("missions", "folder", value=folder)
            self._settings.save_settings()

        self.accept()

    # ── Public API ─────────────────────────────────────────────────────────────

    def lever_arms(self) -> LeverArms:
        return LeverArms(
            x_m=self._la_x.value(),
            y_m=self._la_y.value(),
            z_m=self._la_z.value(),
        )

    def project_params(self) -> dict:
        """Returns kwargs for MissionManager.create_project()."""
        return {
            "name": self._name_edit.text().strip(),
            "operator": self._operator_edit.text().strip(),
            "lever_arms": self.lever_arms(),
            "max_size_mb": self._max_size_spin.value(),
        }

    def missions_folder(self) -> str:
        return self._folder_edit.text().strip()
