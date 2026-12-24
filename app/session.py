"""Trạng thái mở hoặc khóa của kho, và tự khóa khi không hoạt động."""
import bcrypt
from PySide6.QtCore import QEvent, QObject, QTimer, Signal

from app.vault import ConfigManager, Vault

AUTO_LOCK_MS = 180_000  # 3 phút
MAX_PIN_ATTEMPTS = 5


class Session(QObject):
    unlocked = Signal()
    locked = Signal()

    def __init__(self, vault=None, parent=None):
        super().__init__(parent)
        self.vault = vault or Vault()
        self.failed_pin_attempts = 0
        self.inactivity_timer = QTimer(self)
        self.inactivity_timer.setInterval(AUTO_LOCK_MS)
        self.inactivity_timer.timeout.connect(self.lock)

    @property
    def is_open(self):
        return self.vault.is_open

    @property
    def has_master(self):
        return bool(ConfigManager.get("master_hash"))

    @property
    def pin_available(self):
        return bool(ConfigManager.get("unlock_pin")) and self.failed_pin_attempts < MAX_PIN_ATTEMPTS

    def create(self, password):
        ConfigManager.set("master_hash", self._hash(password))
        self._open()

    def unlock_password(self, password):
        if not self._matches(password, "master_hash"):
            return False
        self._open()
        return True

    def unlock_pin(self, pin):
        if not self.pin_available:
            return False
        if not self._matches(pin, "unlock_pin"):
            self.failed_pin_attempts += 1
            return False
        self._open()
        return True

    def set_pin(self, pin):
        ConfigManager.set("unlock_pin", self._hash(pin))

    def remove_pin(self):
        ConfigManager.set("unlock_pin", "")

    @staticmethod
    def _hash(text):
        return bcrypt.hashpw(text.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")

    @staticmethod
    def _matches(text, key):
        return bcrypt.checkpw(text.encode("utf-8")[:72], ConfigManager.get(key).encode("utf-8"))

    def _open(self):
        self.failed_pin_attempts = 0
        self.vault.is_open = True
        self.apply_auto_lock()
        self.unlocked.emit()

    def lock(self):
        if not self.is_open:
            return
        self.inactivity_timer.stop()
        self.vault.is_open = False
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
