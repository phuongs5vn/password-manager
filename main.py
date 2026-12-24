import sys

from PySide6.QtWidgets import QApplication

from app.ui.controller import AppController
from app.ui.theme import stylesheet
from app.vault import ConfigManager, init_db


def main():
    init_db()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)
    app.setStyleSheet(stylesheet(ConfigManager.get("theme", "Dark Mode")))
    controller = AppController()
    controller.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
