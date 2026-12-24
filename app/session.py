"""Trạng thái mở hoặc khóa của kho, mã PIN, và tự khóa khi không hoạt động.

Mã PIN chỉ mở lại được kho trong cùng một lần chạy app. Phần cần để thử PIN chỉ nằm
trong RAM, còn trên ổ đĩa thì mọi thứ về PIN đều được mã hóa bằng khóa dữ liệu.
"""
import base64

from PySide6.QtCore import QEvent, QObject, QTimer, Signal

from app import crypto
from app.vault import Vault, VaultError, WrongPassword

AUTO_LOCK_MS = 180_000  # 3 phút
MAX_PIN_ATTEMPTS = 5
MIN_PIN_LENGTH = 6
PIN_AAD = b"pm2|pin"


def valid_pin(pin):
    return pin.isascii() and pin.isdigit() and len(pin) >= MIN_PIN_LENGTH


class Session(QObject):
    unlocked = Signal()
    locked = Signal()

    def __init__(self, vault=None, parent=None):
        super().__init__(parent)
        self.vault = vault or Vault()
        self._pin_box = None  # (khóa dữ liệu đã mã hóa bằng PIN, salt, tham số), chỉ có khi đang khóa
        self.pin_attempts_left = 0
        self.inactivity_timer = QTimer(self)
        self.inactivity_timer.setInterval(AUTO_LOCK_MS)
        self.inactivity_timer.timeout.connect(self.lock)

    @property
    def is_open(self):
        return self.vault.is_open

    def create(self, password):
        self.adopt(Vault.create(self.vault.path, password))

    def adopt(self, vault):
        """Nhận một kho vừa tạo và đang mở."""
        self.vault = vault
        self._opened()

    def unlock_password(self, password):
        """False nếu sai mật khẩu. File kho hỏng thì báo VaultCorrupt."""
        try:
            self.vault.unlock(password)
        except WrongPassword:
            return False
        self._opened()
        return True

    # ------------------------------------------------------------------- PIN

    @property
    def has_pin(self):
        return self.vault.setting("pin") is not None

    @property
    def pin_available(self):
        """Đang khóa và có thể mở lại bằng PIN."""
        return self._pin_box is not None

    def set_pin(self, password, pin):
        if not valid_pin(pin):
            raise VaultError(f"Mã PIN phải có ít nhất {MIN_PIN_LENGTH} chữ số.")
        if not self.vault.verify_password(password):
            raise WrongPassword
        salt = crypto.random_salt()
        key = crypto.derive_key(pin, salt, crypto.KDF)
        self.vault.set_settings(pin={"salt": base64.b64encode(salt).decode(),
                                     "key": base64.b64encode(key).decode(), "kdf": dict(crypto.KDF)})

    def remove_pin(self, password):
        if not self.vault.verify_password(password):
            raise WrongPassword
        self.vault.set_settings(pin=None)

    def unlock_pin(self, pin):
        """Sai đủ số lần thì bỏ phần giữ trong RAM, từ đó chỉ mở được bằng mật khẩu chính."""
        if not self.pin_available:
            return False
        sealed, salt, kdf = self._pin_box
        try:
            data_key = crypto.open_sealed(crypto.derive_key(pin, salt, kdf), sealed, PIN_AAD)
        except crypto.InvalidTag:
            self.pin_attempts_left -= 1
            if self.pin_attempts_left <= 0:
                self._pin_box = None
            return False
        self.vault.open_with_key(data_key)
        self._opened()
        return True

    def _prepare_pin(self):
        pin = self.vault.setting("pin")
        if pin is None:
            self._pin_box = None
            return
        sealed = self.vault.seal_data_key(base64.b64decode(pin["key"]), PIN_AAD)
        self._pin_box = (sealed, base64.b64decode(pin["salt"]), pin["kdf"])
        self.pin_attempts_left = MAX_PIN_ATTEMPTS

    # ------------------------------------------------------------- mở và khóa

    def _opened(self):
        self._pin_box = None
        self.apply_auto_lock()
        self.unlocked.emit()

    def lock(self):
        if not self.is_open:
            return
        self.inactivity_timer.stop()
        try:
            self._prepare_pin()
        except Exception:  # lỗi ở phần PIN không được cản việc khóa
            self._pin_box = None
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
