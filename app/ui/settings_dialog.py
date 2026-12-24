from PySide6.QtCore import Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QKeySequenceEdit, QLabel,
                               QPushButton, QTabWidget, QVBoxLayout, QWidget)

from app.autofill import parse_hotkey
from app.ui import dialogs
from app.vault import ConfigManager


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
        self.theme_combo.addItem("Tối", "Dark Mode")
        self.theme_combo.addItem("Sáng", "Light Mode")
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(ConfigManager.get("theme"))))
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
        self.btn_set_pin = QPushButton("Đặt hoặc đổi mã PIN")
        self.btn_set_pin.setStyleSheet("background-color: #198754; padding: 8px; color: white; font-weight: bold;")
        self.btn_set_pin.clicked.connect(self.set_pin)
        self.btn_remove_pin = QPushButton("Gỡ mã PIN")
        self.btn_remove_pin.setStyleSheet("background-color: #dc3545; padding: 8px; color: white; font-weight: bold; margin-top: 10px;")
        self.btn_remove_pin.clicked.connect(self.remove_pin)
        self.auto_lock_cb = QCheckBox("Tự khóa sau 3 phút không thao tác")
        self.auto_lock_cb.setStyleSheet("margin-top: 15px; font-weight: bold;")
        self.auto_lock_cb.setChecked(self.vault.setting("auto_lock"))
        for widget in (self.btn_set_pin, self.btn_remove_pin, self.auto_lock_cb):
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

    def set_pin(self):
        pin = dialogs.ask_secret(self, "Đặt mã PIN", "Mã PIN mới, ít nhất 6 chữ số:")
        if pin is None:
            return
        if not (pin.isascii() and pin.isdigit() and len(pin) >= 6):
            dialogs.warn(self, "Mã PIN chưa hợp lệ", "Mã PIN phải có ít nhất 6 chữ số.")
            return
        self.session.set_pin(pin)
        dialogs.info(self, "Xong", "Đã đặt mã PIN.")

    def remove_pin(self):
        if dialogs.ask(self, "Gỡ mã PIN", "Gỡ mã PIN và chỉ dùng mật khẩu chính?", "Gỡ PIN"):
            self.session.remove_pin()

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
        if theme != ConfigManager.get("theme", "Dark Mode"):
            ConfigManager.set("theme", theme)
            dialogs.info(self, "Đã lưu", "Màu nền mới có hiệu lực khi mở lại app.")
        if not self.session.is_open:
            return
        self.vault.set_settings(human_typing=self.human_typing_cb.isChecked(),
                                auto_lock=self.auto_lock_cb.isChecked(),
                                autofill_delay=self.delay_combo.currentData(), hotkey=hotkey)
        self.session.apply_auto_lock()
        self.accept()
