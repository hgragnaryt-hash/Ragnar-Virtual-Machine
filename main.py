"""Ragnar Virtual Machine (RVM) - Entry point."""
from __future__ import annotations
import os
import sys
from pathlib import Path

# Ensure local package import when frozen
if getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(sys._MEIPASS)))  # type: ignore[attr-defined]
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

from rvm import __app_name__, __version__
from rvm.config.settings import Settings
from rvm.utils.i18n import I18n
from rvm.utils.logger import setup_logger
from rvm.ui.main_window import MainWindow


def resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", None) or str(Path(__file__).resolve().parent)
    return str(Path(base) / rel)


def main() -> int:
    settings = Settings()
    log = setup_logger(Path(settings.get("log_dir")))
    log.info("Iniciando %s %s", __app_name__, __version__)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("Ragnar")

    i18n = I18n(settings.get("language"))
    icon = resource_path("rvm/resources/icons/rvm.ico")
    win = MainWindow(settings, i18n, icon_path=icon)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
