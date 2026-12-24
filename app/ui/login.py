from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from app.ui import dialogs
from app.ui.password_form import NewPasswordForm
from app.vault import VaultError


def _heading(text):
    label = QLabel(text)
    label.setAlignment(Qt.AlignCenter)
    label.setStyleSheet("font-size: 18px; font-weight: bold;")
    return label


class LoginView(QWidget):
    """Màn hình mở khóa."""

    def __init__(self, session, notice=""):
        super().__init__()
        self.session = session
        self.setWindowTitle("Password Manager")
        self.setFixedSize(400, 230)
        self.setStyleSheet("background-color: #1e1e1e; color: white; font-family: Arial;")
        self.title_label = _heading("Mở kho")
        self.notice = QLabel(notice)
        self.notice.setWordWrap(True)
        self.notice.setAlignment(Qt.AlignCenter)
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Mật khẩu chính")
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setStyleSheet("background-color: #2d2d2d; padding: 10px;")
        self.password_input.returnPressed.connect(self.process_auth)
        self.btn_submit = QPushButton("Mở khóa")
        self.btn_submit.setStyleSheet("background-color: #0d6efd; padding: 10px;")
        self.btn_submit.clicked.connect(self.process_auth)
        layout = QVBoxLayout(self)
        for widget in (self.title_label, self.notice, self.password_input, self.btn_submit):
            layout.addWidget(widget)

    def process_auth(self):
        text = self.password_input.text()
        if not text:
            return
        self.password_input.clear()
        try:
            if not self.session.unlock_password(text):
                self.notice.setText("Sai mật khẩu chính.")
        except VaultError as error:
            self.notice.setText(str(error))


class WelcomeView(QWidget):
    """Màn hình khi chưa có kho."""

    def __init__(self, session, notice=""):
        super().__init__()
        self.session = session
        self.setWindowTitle("Password Manager")
        self.setMinimumWidth(440)
        self.notice = QLabel(notice)
        self.notice.setWordWrap(True)
        self.form = NewPasswordForm("Mật khẩu chính:")
        self.btn_create = QPushButton("Tạo kho mới")
        self.btn_create.clicked.connect(self.create)
        self.layout_ = QVBoxLayout(self)
        for widget in (_heading("Tạo kho mật khẩu"), self.notice, self.form, self.btn_create):
            self.layout_.addWidget(widget)

    def create(self):
        problem = self.form.problem()
        if problem:
            dialogs.warn(self, "Chưa tạo được kho", problem)
            return
        try:
            self.session.create(self.form.password())
        except (VaultError, OSError) as error:
            dialogs.warn(self, "Chưa tạo được kho", str(error))
            return
        self.form.clear()
