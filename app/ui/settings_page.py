"""Trang Cài đặt."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QCheckBox, QFormLayout, QHBoxLayout, QKeySequenceEdit, QVBoxLayout,
                               QWidget)

from app.autofill import parse_hotkey
from app.session import MIN_PIN_LENGTH, valid_pin
from app.ui import dialogs, theme
from app.ui.data_tab import DataTab
from app.ui.password_form import ChangePasswordDialog
from app.ui.widgets import Dropdown, button, card, label, page_header, scroll, tab_widget


class HotkeyEdit(QKeySequenceEdit):
    editing = Signal(bool)

    def __init__(self):
        super().__init__()
        self.setMaximumSequenceLength(1)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.editing.emit(True)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.editing.emit(False)


def _form():
    """Biểu mẫu hẹp cho dễ đọc, nhãn thẳng hàng giữa ô nhập."""
    tab = QWidget()
    outer = QVBoxLayout(tab)
    content = QWidget()
    content.setMaximumWidth(620)
    layout = QFormLayout(content)
    layout.setVerticalSpacing(12)
    layout.setHorizontalSpacing(16)
    layout.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    outer.addWidget(content)
    outer.addStretch()
    return tab, layout


class SettingsPage(QWidget):
    saved = Signal()
    data_changed = Signal()  # vừa nhập thêm tài khoản

    def __init__(self, session, hotkey_free=lambda text: True, say=lambda text: None):
        """hotkey_free(text) cho biết phím tắt có đang bị app khác giữ không."""
        super().__init__()
        self.session = session
        self.vault = session.vault
        self.hotkey_free = hotkey_free
        self.say = say
        self.tabs = tab_widget()
        self.data_tab = DataTab(session)
        self.data_tab.imported.connect(self._imported)
        for title, tab in (("Giao diện", self._appearance_tab()), ("Tự điền", self._autofill_tab()),
                           ("Bảo mật", self._security_tab()), ("Dữ liệu", self.data_tab),
                           ("Giới thiệu", self._about_tab())):
            self.tabs.addTab(scroll(tab), title)
        self.btn_save = button("Lưu cài đặt", self.save_settings, "primary")
        bottom = QHBoxLayout()
        bottom.addStretch()
        bottom.addWidget(self.btn_save)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addLayout(page_header("Cài đặt", "Theo ý bạn"))
        layout.addWidget(card(self.tabs), 1)
        layout.addLayout(bottom)
        self.load_values()

    def _appearance_tab(self):
        tab, layout = _form()
        self.theme_combo = Dropdown((("Tối (mực)", "dark"), ("Sáng (giấy)", "light")))
        layout.addRow("Màu nền:", self.theme_combo)
        return tab

    def _autofill_tab(self):
        tab, layout = _form()
        self.delay_combo = Dropdown((f"{seconds} giây", seconds) for seconds in (1, 2, 3))
        self.hotkey_input = HotkeyEdit()
        self.human_typing_cb = QCheckBox("Gõ chậm và ngắt quãng như người thật")
        layout.addRow("Chờ sau khi bấm nút:", self.delay_combo)
        layout.addRow("Phím tắt:", self.hotkey_input)
        layout.addRow(label("Phím tắt điền ngay vào cửa sổ đang mở và tự tìm tài khoản hợp với nó. "
                            "App chưa chắc thì sẽ hỏi lại.", "muted", wrap=True))
        layout.addRow(self.human_typing_cb)
        return tab

    def _security_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(12)
        self.btn_password = button("Đổi mật khẩu chính", self.change_password)
        self.btn_set_pin = button("", self.set_pin)
        self.btn_remove_pin = button("Gỡ mã PIN", self.remove_pin, "danger")
        row = QHBoxLayout()
        for widget in (self.btn_password, self.btn_set_pin, self.btn_remove_pin):
            row.addWidget(widget)
        row.addStretch()
        self.update_pin_buttons()
        self.auto_lock_cb = QCheckBox("Tự khóa sau 3 phút không thao tác")
        layout.addLayout(row)
        layout.addWidget(label("Mã PIN chỉ mở lại nhanh khi app tự khóa. Mở app mới thì vẫn cần mật khẩu "
                               "chính.", "muted", wrap=True))
        layout.addWidget(self.auto_lock_cb)
        layout.addStretch()
        return tab

    def _about_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(label("Password Manager", "heading"))
        layout.addWidget(label("Trình quản lý mật khẩu offline cho một người dùng.\n\n"
                               "Tên ở bản đầu tiên: Cai' dell' ma'", "soft", wrap=True))
        layout.addStretch()
        return tab

    def load_values(self):
        """Đưa cài đặt trong kho lên màn hình. Gọi lại mỗi lần mở trang và sau khi khôi phục."""
        self.theme_combo.choose(self.vault.get_pref("theme"))
        self.delay_combo.choose(self.vault.setting("autofill_delay"))
        self.hotkey_input.setKeySequence(QKeySequence(self.vault.setting("hotkey")))
        self.human_typing_cb.setChecked(self.vault.setting("human_typing"))
        self.auto_lock_cb.setChecked(self.vault.setting("auto_lock"))

    def _imported(self, settings_changed):
        if settings_changed:
            self.load_values()
            self.saved.emit()
        self.data_changed.emit()

    def change_password(self):
        if dialogs.run(ChangePasswordDialog(self.vault, self)):
            dialogs.info(self, "Đã đổi mật khẩu chính", "Từ giờ hãy dùng mật khẩu mới để mở kho.")

    def update_pin_buttons(self):
        self.btn_set_pin.setText("Đổi mã PIN" if self.session.has_pin else "Đặt mã PIN")
        self.btn_remove_pin.setEnabled(self.session.has_pin)

    def set_pin(self):
        password = dialogs.confirm_master(self, self.vault)
        if password is None:
            return
        pin = dialogs.ask_secret(self, "Đặt mã PIN", f"Mã PIN mới, ít nhất {MIN_PIN_LENGTH} chữ số:")
        if pin is None:
            return
        if not valid_pin(pin):
            dialogs.warn(self, "Mã PIN chưa hợp lệ", f"Mã PIN phải có ít nhất {MIN_PIN_LENGTH} chữ số.")
            return
        if dialogs.ask_secret(self, "Đặt mã PIN", "Gõ lại mã PIN lần nữa:") != pin:
            dialogs.warn(self, "Chưa đặt mã PIN", "Hai lần gõ mã PIN chưa giống nhau.")
            return
        if not dialogs.attempt(self, "Chưa đặt mã PIN", lambda: self.session.set_pin(password, pin)):
            return
        self.update_pin_buttons()
        dialogs.info(self, "Đã đặt mã PIN", "Lần tới khi app tự khóa, bạn mở lại được bằng mã PIN.")

    def remove_pin(self):
        password = dialogs.confirm_master(self, self.vault)
        if password is None:
            return
        if not dialogs.attempt(self, "Chưa gỡ được mã PIN", lambda: self.session.remove_pin(password)):
            return
        self.update_pin_buttons()
        dialogs.info(self, "Đã gỡ mã PIN", "Từ giờ app chỉ mở bằng mật khẩu chính.")

    def save_settings(self):
        hotkey = self.hotkey_input.keySequence().toString(QKeySequence.PortableText)
        try:
            parse_hotkey(hotkey)
        except ValueError as error:
            dialogs.warn(self, "Phím tắt chưa hợp lệ", str(error))
            return
        if hotkey != self.vault.setting("hotkey") and not self.hotkey_free(hotkey):
            dialogs.warn(self, "Phím tắt đang bận",
                         f"Một app khác đang dùng {hotkey}. Hãy chọn phím khác.")
            return
        chosen = self.theme_combo.currentData()
        if not dialogs.attempt(self, "Chưa lưu cài đặt", lambda: self.vault.set_settings(
                {"theme": chosen}, human_typing=self.human_typing_cb.isChecked(),
                auto_lock=self.auto_lock_cb.isChecked(),
                autofill_delay=self.delay_combo.currentData(), hotkey=hotkey)):
            return
        if chosen != theme.name():
            theme.apply(chosen)
        self.say("Đã lưu cài đặt.")
        self.saved.emit()
