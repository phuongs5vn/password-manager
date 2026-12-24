"""Cửa sổ chính: thanh trên cùng, các trang, và dòng trạng thái."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from app.health import Checker
from app.ui.health_page import HealthPage
from app.ui.login import MINIMUM_SIZE, WINDOW_SIZE
from app.ui.map_page import MapPage
from app.ui.settings_page import SettingsPage
from app.ui.vault_page import VaultPage
from app.ui.widgets import APP_NAME, Choices, breakable, button, label, seal


class MainWindow(QWidget):
    def __init__(self, session, autofill, clipboard, hotkey):
        super().__init__()
        self.session = session
        self.vault = session.vault
        self.hotkey = hotkey
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(*MINIMUM_SIZE)
        self.resize(*WINDOW_SIZE)

        self.status = label("", "soft", wrap=True)
        self.checker = Checker()
        self.vault_page = VaultPage(session, autofill, clipboard, self.say, self.checker)
        self.map_page = MapPage(session, lambda account_id: self.vault_page.open_editor(account_id, links=True))
        self.health_page = HealthPage(session, self.checker, self.vault_page.open_editor)
        self.settings_page = SettingsPage(session, self.hotkey_free, self.say)
        self.settings_page.saved.connect(self._settings_saved)
        self.settings_page.data_changed.connect(self.vault_page.load_data)
        self.settings_page.hotkey_input.editing.connect(self._hotkey_editing)

        self.stack = QStackedWidget()
        self.nav = Choices()
        self.btn_lock = button("Khóa ngay", session.lock)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(seal())
        top.addSpacing(6)
        top.addWidget(label(APP_NAME, "brand"))
        top.addStretch()
        for text, page in self._pages():
            item = button(text, lambda p=page: self.show_page(p), checkable=True)
            self.stack.addWidget(page)
            top.addWidget(self.nav.add(item))
        top.addSpacing(6)
        top.addWidget(self.btn_lock)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 20, 28, 16)
        layout.setSpacing(14)
        layout.addLayout(top)
        layout.addWidget(self.stack, 1)
        layout.addWidget(self.status)
        self.status.hide()
        # Đủ rộng cho cả hàng nút trên cùng
        self.setMinimumWidth(max(MINIMUM_SIZE[0], self.minimumSizeHint().width()))

        QShortcut(QKeySequence("Ctrl+K"), self, activated=self._go_to_search)
        self.show_page(self.vault_page)
        self.vault_page.table.setFocus()

    def _pages(self):
        return (("Kho", self.vault_page), ("Bản đồ", self.map_page), ("Sức khỏe", self.health_page),
                ("Cài đặt", self.settings_page))

    def show_page(self, page):
        if page is self.vault_page:
            page.weekly.load()  # điểm tựa có thể vừa đổi ở trang Bản đồ
        if page is self.settings_page:
            page.load_values()  # bỏ những thay đổi chưa lưu ở lần xem trước
        elif page in (self.map_page, self.health_page):
            page.load()
        self.stack.setCurrentWidget(page)
        self.nav.select(self.nav.buttons[self.stack.currentIndex()])

    def _go_to_search(self):
        self.show_page(self.vault_page)
        self.vault_page.focus_search()

    def say(self, text, alert=False):
        self.status.setText(text)
        self.status.setVisible(bool(text))
        if alert:
            QApplication.alert(self)  # nháy biểu tượng trên thanh taskbar, không cướp con trỏ

    def wipe(self):
        """Bỏ mọi nội dung đang hiện, gọi khi khóa app."""
        self.vault_page.wipe()
        self.map_page.wipe()
        self.health_page.wipe()
        self.status.clear()

    def show_opening_notes(self):
        if self.vault.upgraded_copy:
            self.say(f"File kho đã đổi sang định dạng mới. Bản sao trước khi đổi nằm ở "
                     f"{breakable(self.vault.upgraded_copy)}, mở bằng mật khẩu chính hiện tại.")
        if self.vault.damaged:
            self.say(f"Có {self.vault.damaged} bản ghi bị hỏng nên không đọc được. "
                     "App giữ nguyên chúng trong file kho. Hãy khôi phục từ bản sao lưu nếu thiếu tài khoản.")

    # ------------------------------------------------------------- phím tắt

    def register_hotkey(self):
        text = self.vault.setting("hotkey")
        if not self.hotkey.register(text):
            self.say(f"Không dùng được phím tắt {text} vì app khác đang giữ. "
                     "Bạn có thể đổi phím trong Cài đặt.")

    def hotkey_free(self, text):
        """Có đăng ký được phím này không. Thử xong thì trả lại phím đang dùng."""
        free = self.hotkey.register(text)
        self.register_hotkey()
        return free

    def _hotkey_editing(self, editing):
        # Nhả phím tắt khi đang gõ phím mới, nếu không thì bấm phím đó trong ô sẽ chạy tự điền
        if editing:
            self.hotkey.unregister()
        elif self.session.is_open:
            self.register_hotkey()

    def autofill_from_hotkey(self):
        if QApplication.activeModalWidget() is None:
            self.vault_page.filler.from_hotkey()

    def _settings_saved(self):
        self.session.apply_auto_lock()
        self.register_hotkey()
        self.vault_page.update_autofill_button()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.stack.currentWidget() is not self.vault_page:
            self.show_page(self.vault_page)
        else:
            super().keyPressEvent(event)
