"""
app.py  —  ProcessingSuite standalone entry point.

Usage:
    python src/processing/app.py                   # opens file dialog
    python src/processing/app.py --file mission.h5 # opens directly
    python src/processing/app.py --file mission.raw

Launched as a detached process by Navigator (no parent-child dependency).
Can also be run standalone from the terminal.
"""

import sys
import os
import argparse

# Allow running as   python src/processing/app.py   from the project root
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

from src.processing.suite_window import ProcessingSuiteWindow


def main():
    parser = argparse.ArgumentParser(description="USBL Processing Suite")
    parser.add_argument("--file", default="", help="Path to .h5 or .raw mission file")
    args = parser.parse_args()

    app = QApplication.instance() or QApplication(sys.argv)
    app.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    # Apply the same theme as Navigator if available
    try:
        from src.core.theme_manager import ThemeManager
        ThemeManager.apply(app, theme="dark")
    except Exception:
        pass

    win = ProcessingSuiteWindow()
    win.show()

    if args.file and os.path.isfile(args.file):
        win.open_file(args.file)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
