"""Nối phiên làm việc với cửa sổ, phím tắt, tự điền và clipboard."""
from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import QApplication

from app.autofill import Autofill, GlobalHotkey, SecretClipboard
from app.session import ActivityFilter, Session
from app.ui import dialogs
from app.ui.dashboard import DashboardView
from app.ui.login import LoginView, WelcomeView


class AppController(QObject):
    def __init__(self, session=None, autofill=None, hotkey=None, clipboard=None):
        super().__init__()
        self.session = session or Session()
        self.autofill = autofill or Autofill(lambda: self.session.is_open)
        self.hotkey = hotkey or GlobalHotkey()
        self.clipboard = clipboard or SecretClipboard()
        self.login = None
        self.dashboard = None
        self._notice = ""

        self.session.unlocked.connect(self._on_unlocked)
        self.session.locked.connect(self._on_locked)
        self.autofill.finished.connect(self._on_autofill_finished)
        # Xếp hàng để không mở cửa sổ ngay trong lúc Qt đang lọc thông điệp của Windows
        self.hotkey.pressed.connect(self._on_hotkey, Qt.QueuedConnection)
        app = QApplication.instance()
        self._activity = ActivityFilter(self.session)
        app.installEventFilter(self._activity)
        app.aboutToQuit.connect(self.shutdown)

    def start(self):
        self._show_login()

    def _show_login(self, minimized=False):
        # Có file kho thì chỉ mời mở khóa, kể cả khi file hỏng: không bao giờ tạo đè lên
        view = LoginView if self.session.vault.exists() else WelcomeView
        self.login = view(self.session, self._notice)
        self._notice = ""
        self.login.showMinimized() if minimized else self.login.show()

    def _on_unlocked(self):
        self.dashboard = DashboardView(self.session, self.autofill, self.clipboard, self.hotkey)
        self.dashboard.register_hotkey()
        self.dashboard.warn_about_damage()
        self.dashboard.show()
        self.login.close()
        self.login.deleteLater()
        self.login = None

    def _on_locked(self):
        # Dừng gõ trước tiên. cancel() trả về rồi thì không còn phím nào được gõ nữa.
        self.autofill.cancel()
        self.hotkey.unregister()
        dashboard, self.dashboard = self.dashboard, None
        dashboard.wipe()
        self.clipboard.clear_if_ours()  # clipboard đang bận thì nó tự hẹn giờ thử lại
        dialogs.close_all()
        # Đang thu nhỏ nghĩa là người dùng ở app khác, đừng nhảy ra cướp con trỏ của họ
        self._show_login(minimized=dashboard.isMinimized())
        dashboard.close()
        dashboard.deleteLater()

    def _on_hotkey(self):
        if self.session.is_open:
            self.dashboard.autofill_from_hotkey()

    def _on_autofill_finished(self, outcome):
        if self.session.is_open:
            self.dashboard.set_status(outcome.value, alert=True)
        elif self.login is not None:
            self.login.notice.setText(outcome.value)
        else:
            self._notice = outcome.value  # đang khóa dở, màn hình đăng nhập sẽ hiện sau

    def shutdown(self):
        self.autofill.cancel()
        self.hotkey.unregister()
        self.clipboard.clear_now()
