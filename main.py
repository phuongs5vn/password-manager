import sys

from PySide6.QtWidgets import QApplication

from app.session import Session
from app.ui.controller import AppController
from app.ui.theme import stylesheet


def main():
    app = QApplication(sys.argv)
    session = Session()
    app.setQuitOnLastWindowClosed(True)
    app.setStyleSheet(stylesheet(session.vault.get_pref("theme")))
    controller = AppController(session)
    controller.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
