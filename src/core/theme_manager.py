"""
Theme Manager — Dark / Light QSS stylesheets for the USBL GUI app.
Apply with: ThemeManager.apply(theme_name, QApplication.instance())
"""

import os

from PySide6.QtWidgets import QApplication, QStyleFactory
from PySide6.QtGui import QPalette, QColor

_ASSETS = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
).replace("\\", "/")

# ── Palette tokens ──────────────────────────────────────────────────────────

_DARK = {
    "bg":        "#1e1e1e",
    "bg2":       "#252525",
    "bg3":       "#2d2d2d",
    "bg4":       "#3a3a3a",
    "border":    "#484848",
    "text":      "#e0e0e0",
    "text_dim":  "#9a9a9a",
    "accent":    "#0078d4",
    "sel":       "#0078d4",
    "sel_text":  "#ffffff",
    "btn_hover": "#4a4a4a",
    "btn_press": "#2a2a2a",
}

_LIGHT = {
    "bg":        "#f2f2f2",
    "bg2":       "#e8e8e8",
    "bg3":       "#ffffff",
    "bg4":       "#d8d8d8",
    "border":    "#999999",
    "text":      "#1a1a1a",
    "text_dim":  "#555555",
    "accent":    "#0078d4",
    "sel":       "#0078d4",
    "sel_text":  "#ffffff",
    "btn_hover": "#c8c8c8",
    "btn_press": "#b8b8b8",
}


def _build_qss(p: dict, theme_name: str = "dark") -> str:
    up_arrow   = f"{_ASSETS}/arrow_up_{theme_name}.svg"
    down_arrow = f"{_ASSETS}/arrow_down_{theme_name}.svg"
    return f"""
/* ── Global ── */
QMainWindow, QDialog, QWidget {{
    background-color: {p["bg"]};
    color: {p["text"]};
}}

/* ── Toolbar ── */
QToolBar {{
    background-color: {p["bg2"]};
    border: none;
    spacing: 4px;
    padding: 2px;
}}
QToolBar QToolButton {{
    background-color: transparent;
    color: {p["text"]};
    border: none;
    border-radius: 3px;
    padding: 3px 6px;
}}
QToolBar QToolButton:hover {{
    background-color: {p["bg4"]};
}}
QToolBar QToolButton:pressed {{
    background-color: {p["btn_press"]};
}}

/* ── Menu ── */
QMenuBar {{
    background-color: {p["bg2"]};
    color: {p["text"]};
}}
QMenuBar::item:selected {{
    background-color: {p["bg4"]};
}}
QMenu {{
    background-color: {p["bg3"]};
    color: {p["text"]};
    border: 1px solid {p["border"]};
}}
QMenu::item:selected {{
    background-color: {p["sel"]};
    color: {p["sel_text"]};
}}

/* ── Buttons ── */
QPushButton {{
    background-color: {p["bg4"]};
    color: {p["text"]};
    border: 1px solid {p["border"]};
    border-radius: 4px;
    padding: 4px 12px;
    min-height: 22px;
}}
QPushButton:hover {{
    background-color: {p["btn_hover"]};
}}
QPushButton:pressed {{
    background-color: {p["btn_press"]};
}}
QPushButton:disabled {{
    color: {p["text_dim"]};
    background-color: {p["bg3"]};
    border-color: {p["border"]};
}}
QPushButton:checked {{
    background-color: {p["accent"]};
    color: #ffffff;
    border-color: {p["accent"]};
}}

/* ── Inputs ── */
QLineEdit, QTextEdit, QPlainTextEdit {{
    background-color: {p["bg3"]};
    color: {p["text"]};
    border: 1px solid {p["border"]};
    border-radius: 3px;
    padding: 2px 5px;
    selection-background-color: {p["sel"]};
    selection-color: {p["sel_text"]};
}}
QLineEdit:focus {{
    border-color: {p["accent"]};
}}
QSpinBox, QDoubleSpinBox {{
    background-color: {p["bg3"]};
    color: {p["text"]};
    border: 1px solid {p["border"]};
    border-radius: 3px;
    padding: 2px 2px 2px 5px;
    min-height: 24px;
    selection-background-color: {p["sel"]};
    selection-color: {p["sel_text"]};
}}
QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {p["accent"]};
}}
QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 16px;
    background-color: {p["bg4"]};
    border-left: 1px solid {p["border"]};
    border-top-right-radius: 3px;
}}
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 16px;
    background-color: {p["bg4"]};
    border-left: 1px solid {p["border"]};
    border-bottom-right-radius: 3px;
}}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
    background-color: {p["btn_hover"]};
}}
QSpinBox::up-button:pressed, QDoubleSpinBox::up-button:pressed,
QSpinBox::down-button:pressed, QDoubleSpinBox::down-button:pressed {{
    background-color: {p["btn_press"]};
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: url({up_arrow});
    width: 7px;
    height: 4px;
}}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: url({down_arrow});
    width: 7px;
    height: 4px;
}}

/* ── ComboBox ── */
QComboBox {{
    background-color: {p["bg3"]};
    color: {p["text"]};
    border: 1px solid {p["border"]};
    border-radius: 3px;
    padding: 2px 24px 2px 6px;
    min-height: 22px;
}}
QComboBox:hover {{
    border-color: {p["accent"]};
}}
QComboBox::drop-down {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 20px;
    border-left: 1px solid {p["border"]};
    border-top-right-radius: 3px;
    border-bottom-right-radius: 3px;
    background-color: {p["bg4"]};
}}
QComboBox::drop-down:hover {{
    background-color: {p["btn_hover"]};
}}
QComboBox::down-arrow {{
    image: url({down_arrow});
    width: 7px;
    height: 4px;
}}
QComboBox QAbstractItemView {{
    background-color: {p["bg3"]};
    color: {p["text"]};
    border: 1px solid {p["border"]};
    selection-background-color: {p["sel"]};
    selection-color: {p["sel_text"]};
}}

/* ── CheckBox / RadioButton ── */
QCheckBox, QRadioButton {{
    color: {p["text"]};
    spacing: 6px;
}}

/* ── Labels ── */
QLabel {{
    color: {p["text"]};
    background-color: transparent;
}}

/* ── GroupBox ── */
QGroupBox {{
    color: {p["text_dim"]};
    border: 1px solid {p["border"]};
    border-radius: 5px;
    margin-top: 10px;
    padding-top: 6px;
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: {p["text_dim"]};
}}

/* ── Tab widget ── */
QTabWidget::pane {{
    background-color: {p["bg"]};
    border: 1px solid {p["border"]};
    border-top: none;
}}
QTabBar::tab {{
    background-color: {p["bg3"]};
    color: {p["text_dim"]};
    border: 1px solid {p["border"]};
    border-bottom: none;
    padding: 6px 16px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}}
QTabBar::tab:selected {{
    background-color: {p["bg"]};
    color: {p["text"]};
    border-bottom: 1px solid {p["bg"]};
}}
QTabBar::tab:hover:!selected {{
    background-color: {p["bg4"]};
}}

/* ── Scrollbars ── */
QScrollBar:vertical {{
    background-color: {p["bg2"]};
    width: 10px;
    border-radius: 5px;
}}
QScrollBar::handle:vertical {{
    background-color: {p["border"]};
    min-height: 20px;
    border-radius: 5px;
}}
QScrollBar::handle:vertical:hover {{
    background-color: {p["text_dim"]};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar:horizontal {{
    background-color: {p["bg2"]};
    height: 10px;
    border-radius: 5px;
}}
QScrollBar::handle:horizontal {{
    background-color: {p["border"]};
    min-width: 20px;
    border-radius: 5px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}

/* ── Slider ── */
QSlider::groove:horizontal {{
    background-color: {p["bg4"]};
    height: 4px;
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background-color: {p["accent"]};
    width: 14px;
    height: 14px;
    border-radius: 7px;
    margin: -5px 0;
}}
QSlider::sub-page:horizontal {{
    background-color: {p["accent"]};
    border-radius: 2px;
}}

/* ── Status bar ── */
QStatusBar {{
    background-color: {p["bg2"]};
    color: {p["text_dim"]};
}}

/* ── Dialog buttons ── */
QDialogButtonBox QPushButton {{
    min-width: 75px;
}}

/* ── Splitter ── */
QSplitter::handle {{
    background-color: {p["border"]};
}}

/* ── Frame ── */
QFrame[frameShape="4"],
QFrame[frameShape="5"] {{
    color: {p["border"]};
}}
"""


THEMES = {
    "dark":  _build_qss(_DARK,  "dark"),
    "light": _build_qss(_LIGHT, "light"),
}

# Expose per-theme token dicts so other code can read colors without re-parsing QSS
PALETTE = {
    "dark":  _DARK,
    "light": _LIGHT,
}


def _build_palette(p: dict) -> QPalette:
    """Build a QPalette from theme tokens — controls native-rendered elements
    (spinbox buttons, combobox arrows, checkbox ticks, scrollbar handles, etc.)."""
    pal = QPalette()
    bg      = QColor(p["bg"])
    bg2     = QColor(p["bg2"])
    bg3     = QColor(p["bg3"])
    bg4     = QColor(p["bg4"])
    border  = QColor(p["border"])
    text    = QColor(p["text"])
    dim     = QColor(p["text_dim"])
    accent  = QColor(p["accent"])
    white   = QColor(p["sel_text"])

    pal.setColor(QPalette.Window,          bg)
    pal.setColor(QPalette.WindowText,      text)
    pal.setColor(QPalette.Base,            bg3)
    pal.setColor(QPalette.AlternateBase,   bg2)
    pal.setColor(QPalette.Text,            text)
    pal.setColor(QPalette.BrightText,      text)
    pal.setColor(QPalette.Button,          bg4)
    pal.setColor(QPalette.ButtonText,      text)
    pal.setColor(QPalette.Highlight,       accent)
    pal.setColor(QPalette.HighlightedText, white)
    pal.setColor(QPalette.Link,            accent)
    pal.setColor(QPalette.Mid,             border)
    pal.setColor(QPalette.Dark,            bg4)
    pal.setColor(QPalette.Light,           bg2)
    pal.setColor(QPalette.Shadow,          bg)
    pal.setColor(QPalette.ToolTipBase,     bg3)
    pal.setColor(QPalette.ToolTipText,     text)
    pal.setColor(QPalette.PlaceholderText, dim)

    # Disabled state
    pal.setColor(QPalette.Disabled, QPalette.Text,       dim)
    pal.setColor(QPalette.Disabled, QPalette.WindowText, dim)
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, dim)
    pal.setColor(QPalette.Disabled, QPalette.Base,       bg2)
    pal.setColor(QPalette.Disabled, QPalette.Button,     bg3)

    return pal


def apply(theme_name: str) -> None:
    """Apply a named theme to the running QApplication instance."""
    qss = THEMES.get(theme_name, THEMES["dark"])
    p   = PALETTE.get(theme_name, _DARK)
    app = QApplication.instance()
    if app is not None:
        # Fusion is the only QStyle that uses QPalette for all native elements
        # (spinbox +/- buttons, combobox arrows, checkbox ticks) — even when QSS
        # is also applied. Windows/WindowsVista styles ignore QPalette for these.
        app.setStyle(QStyleFactory.create("Fusion"))
        app.setPalette(_build_palette(p))
        app.setStyleSheet(qss)


def text_color(theme_name: str) -> str:
    """Return the main text color hex for the given theme (for inline setStyleSheet calls)."""
    return PALETTE.get(theme_name, _DARK)["text"]


def dim_color(theme_name: str) -> str:
    """Return the dimmed/secondary text color hex for the given theme."""
    return PALETTE.get(theme_name, _DARK)["text_dim"]


def bg_color(theme_name: str) -> str:
    """Return the primary background color for the given theme."""
    return PALETTE.get(theme_name, _DARK)["bg"]
