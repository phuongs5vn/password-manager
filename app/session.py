"""Trạng thái mở hoặc khóa của kho, và tự khóa khi không hoạt động."""
from PySide6.QtCore import QEvent, QObject, QTimer, Signal

from app.vault import Vault, WrongPassword

AUTO_LOCK_MS = 180_000  # 3 phút


class Session(QObject):
    unlocked = Signal()
    locked = Signal()

    def __init__(self, vault=None, parent=None):
        super().__init__(parent)
        self.vault = vault or Vault()
        self.inactivity_timer = QTimer(self)
        self.inactivity_timer.setInterval(AUTO_LOCK_MS)
        self.inactivity_timer.timeout.connect(self.lock)

    @property
    def is_open(self):
        return self.vault.is_open

    def create(self, password):
        self.vault = Vault.create(self.vault.path, password)
        self._opened()

    def unlock_password(self, password):
        """False nếu sai mật khẩu. File kho hỏng thì báo VaultCorrupt."""
        try:
            self.vault.unlock(password)
        except WrongPassword:
            return False
        self._opened()
        return True

    def _opened(self):
        self.apply_auto_lock()
        self.unlocked.emit()

    def lock(self):
        if not self.is_open:
            return
        self.inactivity_timer.stop()
        self.vault.lock()
        self.locked.emit()

    def apply_auto_lock(self):
        """Gọi sau khi đổi cài đặt để có tác dụng ngay."""
        if self.is_open and self.vault.setting("auto_lock"):
            self.inactivity_timer.start()
        else:
            self.inactivity_timer.stop()

    def note_activity(self):
        if self.inactivity_timer.isActive():
            self.inactivity_timer.start()


class ActivityFilter(QObject):
    """Đặt lại đồng hồ tự khóa mỗi khi có thao tác chuột hoặc phím trong app."""

    EVENTS = (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.Wheel, QEvent.KeyPress)

    def __init__(self, session):
        super().__init__(session)
        self._session = session

    def eventFilter(self, obj, event):
        if event.type() in self.EVENTS:
            self._session.note_activity()
        return False
