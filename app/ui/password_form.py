"""Ô đặt mật khẩu mới gõ hai lần, dùng khi tạo kho, chuyển kho, đổi mật khẩu và sao lưu."""
from PySide6.QtWidgets import QCheckBox, QLineEdit, QVBoxLayout, QWidget

from app.ui import dialogs
from app.ui.widgets import Dialog, button, label
from app.vault import password_problem

LOSS_WARNING = "Quên mật khẩu này là mất toàn bộ dữ liệu. App không có cách nào khôi phục."
HINT = "Ít nhất 12 ký tự. Nên dùng một cụm nhiều từ dễ nhớ với riêng bạn."


def secret_field():
    field = QLineEdit()
    field.setEchoMode(QLineEdit.Password)
    return field


class NewPasswordForm(QWidget):
    def __init__(self, title="Mật khẩu chính mới:", warning=LOSS_WARNING, hint=HINT):
        super().__init__()
        self.first = secret_field()
        self.second = secret_field()
        self.understood = QCheckBox("Tôi đã hiểu")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for widget in (label(title), self.first, label("Gõ lại lần nữa:"), self.second,
                       label(hint, "muted", wrap=True), label(warning, "danger", wrap=True), self.understood):
            layout.addWidget(widget)

    def problem(self):
        if self.first.text() != self.second.text():
            return "Hai lần gõ mật khẩu chưa giống nhau."
        problem = password_problem(self.first.text())
        if problem:
            return problem
        if not self.understood.isChecked():
            return "Hãy đánh dấu ô “Tôi đã hiểu” trước khi tiếp tục."
        return None

    def password(self):
        return self.first.text()

    def clear(self):
        self.first.clear()
        self.second.clear()


class ChangePasswordDialog(Dialog):
    def __init__(self, vault, parent=None):
        super().__init__("Đổi mật khẩu chính", parent)
        self.vault = vault
        self.current = secret_field()
        self.form = NewPasswordForm()
        self.btn_save = button("Đổi mật khẩu", self.save, "primary")
        self.btn_save.setDefault(True)
        layout = self.body
        layout.addWidget(label("Mật khẩu chính hiện tại:"))
        layout.addWidget(self.current)
        layout.addWidget(self.form)
        layout.addWidget(self.btn_save)

    def save(self):
        problem = self.form.problem()
        if problem:
            dialogs.warn(self, "Chưa đổi được", problem)
            return
        if dialogs.attempt(self, "Chưa đổi được", lambda: self.vault.change_password(
                self.current.text(), self.form.password())):
            self.accept()
