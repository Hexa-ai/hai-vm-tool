"""Entry point. Bootstraps QApplication and shows the main window."""
from __future__ import annotations

import sys


def main() -> int:
    from PySide6.QtWidgets import QApplication
    from vm_tool.logging_setup import setup_logging
    from vm_tool.ui.main_window import MainWindow

    setup_logging()
    app = QApplication(sys.argv)
    app.setApplicationName("vm-tool")
    window = MainWindow()
    window.show()
    return app.exec()
