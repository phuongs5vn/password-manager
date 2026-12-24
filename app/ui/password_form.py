"""Ô đặt mật khẩu mới gõ hai lần, dùng khi tạo kho, chuyển kho, đổi mật khẩu và sao lưu."""
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout, QWidget)

from app.ui import dialogs
from app.vault import VaultError, password_problem

LOSS_WARNING = "Quên mật khẩu này là mất toàn bộ dữ liệu. App không có cách nào khôi phục."
HINT = "Ít nhất 12 ký tự. Nên dùng một cụm nhiều từ dễ nhớ với riêng bạn."


def secret_field():
    field = QLineEdit()
    field.setEchoMode(QLineEdit.Password)
    return field


class NewPasswordForm(QWidget):
    def __init__(self, label="Mật khẩu chính mới:", warning=LOSS_WARNING, hint=HINT):
        super().__init__()
        self.first = secret_field()
        self.second = secret_field()
        self.understood = QCheckBox("Tôi đã hiểu")
        layout = QFormLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setRowWrapPolicy(QFormLayout.WrapAllRows)
        layout.addRow(label, self.first)
        layout.addRow("Gõ lại lần nữa:", self.second)
        for text in (hint, f"<b>{warning}</b>"):
            note = QLabel(text)
            note.setWordWrap(True)
            layout.addRow(note)
        layout.addRow(self.understood)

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


class ChangePasswordDialog(QDialog):
    def __init__(self, vault, parent=None):
        super().__init__(parent)
        self.vault = vault
        self.setWindowTitle("Đổi mật khẩu chính")
        self.setMinimumWidth(420)
        self.current = secret_field()
        self.form = NewPasswordForm()
        self.btn_save = QPushButton("Đổi mật khẩu")
        self.btn_save.clicked.connect(self.save)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Mật khẩu chính hiện tại:"))
        layout.addWidget(self.current)
        layout.addWidget(self.form)
        layout.addWidget(self.btn_save)

    def save(self):
        problem = self.form.problem()
        if problem:
            dialogs.warn(self, "Chưa đổi được", problem)
            return
        try:
            self.vault.change_password(self.current.text(), self.form.password())
        except VaultError as error:
            dialogs.warn(self, "Chưa đổi được", str(error))
            return
        self.accept()
