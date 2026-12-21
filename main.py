#!/usr/bin/env python3
"""
SINAPS Map Viewer - Main Entry Point
Maritime tracking and visualization system for vessel and drone data
"""

import sys
from pathlib import Path

# Add src directory to Python path
src_path = Path(__file__).parent / "src"
sys.path.insert(0, str(src_path))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

# Import core modules
from src.core.settings_manager import SettingsManager
from src.core import theme_manager


def main():
    """Main application entry point"""

    # Create Qt application
    app = QApplication(sys.argv)
    app.setApplicationName("SINAPS Map Viewer")
    app.setApplicationVersion("1.0.0")
    app.setOrganizationName("SINAPS")

    # Initialize settings
    print("="*60)
    print("SINAPS MAP VIEWER")
    print("="*60)

    settings = SettingsManager("config/config.json")

    # Apply saved theme before creating any window
    theme_name = settings.get("display", "theme", default="dark")
    theme_manager.apply(theme_name)

    print("\n[OK] Settings loaded")
    print(f"[OK] Database: {settings.get('database', 'db_path') or 'Not configured'}")
    print(f"[OK] Export dir: {settings.get('csv_export', 'export_directory')}")

    # Initialize main window
    from src.gui.main_window import MainWindow
    main_window = MainWindow(settings)
    main_window.show()

    print("[OK] Main window opened")
    print("\n" + "="*60)

    # Run event loop
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
