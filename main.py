import sys

from PySide6.QtWidgets import QApplication

from app.ui.login import LoginView
from app.ui.theme import stylesheet
from app.vault import ConfigManager, init_db

if __name__ == "__main__":
    init_db()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)
    app.setStyleSheet(stylesheet(ConfigManager.get('theme', 'Dark Mode')))

    login = LoginView()
    login.show()
    sys.exit(app.exec())
