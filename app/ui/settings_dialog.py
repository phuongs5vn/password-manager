from PySide6.QtCore import Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QKeySequenceEdit, QLabel,
                               QPushButton, QTabWidget, QVBoxLayout, QWidget)

from app.autofill import parse_hotkey
from app.session import MIN_PIN_LENGTH, valid_pin
from app.ui import dialogs
from app.ui.password_form import ChangePasswordDialog
from app.vault import VaultError


class SettingsDialog(QDialog):
    export_requested = Signal()
    import_requested = Signal()

    def __init__(self, session, hotkey_free=lambda text: True, parent=None):
        """hotkey_free(text) cho biết phím tắt có đang bị app khác giữ không."""
        super().__init__(parent)
        self.session = session
        self.vault = session.vault
        self.hotkey_free = hotkey_free
        self.setWindowTitle("Cài đặt")
        self.setMinimumSize(440, 360)
        self.setStyleSheet("background-color: #2d2d2d; color: white;")
        tabs = QTabWidget()
        tabs.setStyleSheet("QTabBar::tab { background: #1e1e1e; padding: 10px; } QTabBar::tab:selected { background: #0d6efd; }")
        tabs.addTab(self._appearance_tab(), "Giao diện")
        tabs.addTab(self._autofill_tab(), "Tự điền")
        tabs.addTab(self._security_tab(), "Bảo mật")
        tabs.addTab(self._data_tab(), "Dữ liệu")
        tabs.addTab(self._about_tab(), "Giới thiệu")
        self.btn_save = QPushButton("Lưu cài đặt")
        self.btn_save.setStyleSheet("background-color: #0d6efd; padding: 10px; font-weight: bold;")
        self.btn_save.clicked.connect(self.save_settings)
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(self.btn_save)

    def _appearance_tab(self):
        tab = QWidget()
        layout = QFormLayout(tab)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Tối", "dark")
        self.theme_combo.addItem("Sáng", "light")
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(self.vault.get_pref("theme"))))
        layout.addRow("Màu nền:", self.theme_combo)
        return tab

    def _autofill_tab(self):
        tab = QWidget()
        layout = QFormLayout(tab)
        self.delay_combo = QComboBox()
        for seconds in (1, 2, 3):
            self.delay_combo.addItem(f"{seconds} giây", seconds)
        self.delay_combo.setCurrentIndex(self.delay_combo.findData(self.vault.setting("autofill_delay")))
        self.hotkey_input = QKeySequenceEdit(QKeySequence(self.vault.setting("hotkey")))
        self.hotkey_input.setMaximumSequenceLength(1)
        self.human_typing_cb = QCheckBox("Gõ chậm và ngắt quãng như người thật")
        self.human_typing_cb.setChecked(self.vault.setting("human_typing"))
        layout.addRow("Chờ trước khi điền:", self.delay_combo)
        layout.addRow("Phím tắt:", self.hotkey_input)
        layout.addRow(self.human_typing_cb)
        return tab

    def _security_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.btn_password = QPushButton("Đổi mật khẩu chính")
        self.btn_password.clicked.connect(self.change_password)
        self.btn_set_pin = QPushButton()
        self.btn_set_pin.setStyleSheet("background-color: #198754; padding: 8px; color: white; font-weight: bold;")
        self.btn_set_pin.clicked.connect(self.set_pin)
        self.btn_remove_pin = QPushButton("Gỡ mã PIN")
        self.btn_remove_pin.setStyleSheet("background-color: #dc3545; padding: 8px; color: white; font-weight: bold;")
        self.btn_remove_pin.clicked.connect(self.remove_pin)
        note = QLabel("Mã PIN chỉ mở lại nhanh khi app tự khóa. Mở app mới thì vẫn cần mật khẩu chính.")
        note.setWordWrap(True)
        self.update_pin_buttons()
        self.auto_lock_cb = QCheckBox("Tự khóa sau 3 phút không thao tác")
        self.auto_lock_cb.setStyleSheet("margin-top: 15px; font-weight: bold;")
        self.auto_lock_cb.setChecked(self.vault.setting("auto_lock"))
        for widget in (self.btn_password, self.btn_set_pin, self.btn_remove_pin, note, self.auto_lock_cb):
            layout.addWidget(widget)
        layout.addStretch()
        return tab

    def _data_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.btn_export = QPushButton("📤 Xuất dữ liệu (JSON)")
        self.btn_export.clicked.connect(self.export_requested)
        self.btn_import = QPushButton("📥 Nhập dữ liệu (JSON)")
        self.btn_import.clicked.connect(self.import_requested)
        layout.addWidget(self.btn_export)
        layout.addWidget(self.btn_import)
        layout.addStretch()
        return tab

    def _about_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        text = QLabel("<b>Password Manager</b><br>Trình quản lý mật khẩu offline cho một người dùng."
                      "<br><br>Tên ở bản đầu tiên: Cai' dell' ma'")
        text.setWordWrap(True)
        layout.addWidget(text)
        layout.addStretch()
        return tab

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
        try:
            self.session.set_pin(password, pin)
        except VaultError as error:
            dialogs.warn(self, "Chưa đặt mã PIN", str(error))
            return
        self.update_pin_buttons()
        dialogs.info(self, "Đã đặt mã PIN", "Lần tới khi app tự khóa, bạn mở lại được bằng mã PIN.")

    def remove_pin(self):
        password = dialogs.confirm_master(self, self.vault)
        if password is None:
            return
        try:
            self.session.remove_pin(password)
        except VaultError as error:
            dialogs.warn(self, "Chưa gỡ được mã PIN", str(error))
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
        theme = self.theme_combo.currentData()
        if theme != self.vault.get_pref("theme", "dark"):
            self.vault.set_pref("theme", theme)
            dialogs.info(self, "Đã lưu", "Màu nền mới có hiệu lực khi mở lại app.")
        if not self.session.is_open:
            return
        self.vault.set_settings(human_typing=self.human_typing_cb.isChecked(),
                                auto_lock=self.auto_lock_cb.isChecked(),
                                autofill_delay=self.delay_combo.currentData(), hotkey=hotkey)
        self.session.apply_auto_lock()
        self.accept()
