import sys

from PySide6.QtWidgets import QApplication

from app.session import Session, hold_vault
from app.ui import dialogs
from app.ui.controller import AppController
from app.ui.theme import stylesheet


def main():
    app = QApplication(sys.argv)
    session = Session()
    try:
        lock = hold_vault(session.vault.path)
    except OSError as error:
        dialogs.warn(None, "Không mở được app", str(error))
        return 1
    if lock is None:
        dialogs.warn(None, "App đang chạy", "Password Manager đang chạy rồi. Hãy dùng cửa sổ đang mở, "
                                            "có thể nó đang thu nhỏ ở thanh taskbar.")
        return 1
    app.setQuitOnLastWindowClosed(True)
    app.setStyleSheet(stylesheet(session.vault.get_pref("theme")))
    controller = AppController(session)
    controller.start()
    code = app.exec()
    lock.unlock()
    return code


if __name__ == "__main__":
    sys.exit(main())
