from dataclasses import replace

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLineEdit

from app.ui import dialogs
from app.ui.generator_dialog import PasswordGeneratorDialog
from app.ui.secret_edit import SecretLineEdit
from app.ui.widgets import Dialog, Dropdown, button, label
from app.vault import Account

# Kho lưu tên gốc bên trái, giao diện hiện tên bên phải
CATEGORIES = {"Social": "Mạng xã hội", "Email": "Email", "Game": "Game",
              "Bank": "Ngân hàng", "Work": "Công việc", "Study": "Học tập"}


def category_label(category):
    return CATEGORIES.get(category, category)


class AccountDialog(Dialog):
    def __init__(self, vault, copy_secret, account=None, parent=None):
        super().__init__("Sửa tài khoản" if account else "Thêm tài khoản", parent)
        self.vault = vault
        self.copy_secret = copy_secret
        self.original = account or Account(category="Social")
        layout = self.body
        layout.setSpacing(6)

        self.title_input = QLineEdit(self.original.title)
        self.title_input.setPlaceholderText("Tên trang web hoặc ứng dụng")
        self.url_input = QLineEdit(self.original.url)
        self.url_input.setPlaceholderText("Ví dụ: https://facebook.com")
        self.username_input = QLineEdit(self.original.username)
        self.username_input.setPlaceholderText("Tên đăng nhập hoặc email")
        self.password_input = SecretLineEdit(copy_secret, self.original.password)
        self.password_input.setEchoMode(QLineEdit.Password)
        self.btn_gen = button("Sinh", self.open_generator)
        pass_layout = QHBoxLayout()
        pass_layout.addWidget(self.password_input)
        pass_layout.addWidget(self.btn_gen)

        self.category_input = Dropdown((text, value) for value, text in CATEGORIES.items())
        if self.original.category not in CATEGORIES:
            # Danh mục lạ (ví dụ nhập từ file) phải giữ nguyên, không đổi ngầm sang mục đầu
            self.category_input.addItem(self.original.category or "(Chưa chọn)", self.original.category)
        self.category_input.choose(self.original.category)

        self.note_input = QLineEdit(self.original.note)
        self.note_input.setPlaceholderText("Ghi chú")
        self.fav_checkbox = QCheckBox("Đánh dấu yêu thích")
        self.fav_checkbox.setChecked(self.original.is_favorite)
        self.btn_save = button("Lưu tài khoản", self.save_data, "primary")
        self.btn_save.setDefault(True)

        for text, field in (("Tên", self.title_input), ("Địa chỉ web", self.url_input),
                             ("Username", self.username_input), ("Mật khẩu", pass_layout),
                             ("Danh mục", self.category_input), ("Ghi chú", self.note_input)):
            layout.addWidget(label(text, "muted"))
            (layout.addLayout if field is pass_layout else layout.addWidget)(field)
        layout.addWidget(self.fav_checkbox)
        layout.addSpacing(8)
        layout.addWidget(self.btn_save)

    def open_generator(self):
        dialog = PasswordGeneratorDialog(self.copy_secret, self)
        if dialogs.run(dialog):
            self.password_input.setText(dialog.result_display.text())
            self.password_input.setEchoMode(QLineEdit.Normal)

    def account(self):
        return replace(self.original, title=self.title_input.text(), url=self.url_input.text(),
                       username=self.username_input.text(), password=self.password_input.text(),
                       category=self.category_input.currentData(), note=self._note(),
                       is_favorite=self.fav_checkbox.isChecked())

    def _note(self):
        # Ô một dòng biến xuống dòng thành dấu cách; chưa sửa thì trả lại đúng ghi chú gốc
        shown = QLineEdit(self.original.note).text()
        return self.original.note if self.note_input.text() == shown else self.note_input.text()

    def save_data(self):
        if not self.title_input.text().strip() or not self.password_input.text():
            dialogs.warn(self, "Thiếu thông tin", "Cần có tên và mật khẩu.")
            return
        if dialogs.attempt(self, "Chưa lưu tài khoản", lambda: self.vault.save(self.account())):
            self.accept()
