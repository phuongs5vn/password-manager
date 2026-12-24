from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from app.session import MAX_PIN_ATTEMPTS
from app.ui import dialogs


class LoginView(QWidget):
    def __init__(self, session, notice=""):
        super().__init__()
        self.session = session
        self.setWindowTitle("Password Manager")
        self.setFixedSize(400, 230)
        self.setStyleSheet("background-color: #1e1e1e; color: white; font-family: Arial;")
        layout = QVBoxLayout(self)
        self.title_label = QLabel()
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setStyleSheet("font-size: 18px; font-weight: bold;")
        self.notice = QLabel(notice)
        self.notice.setWordWrap(True)
        self.notice.setAlignment(Qt.AlignCenter)
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setStyleSheet("background-color: #2d2d2d; padding: 10px;")
        self.password_input.returnPressed.connect(self.process_auth)
        self.btn_submit = QPushButton("Mở khóa")
        self.btn_submit.setStyleSheet("background-color: #0d6efd; padding: 10px;")
        self.btn_submit.clicked.connect(self.process_auth)
        for widget in (self.title_label, self.notice, self.password_input, self.btn_submit):
            layout.addWidget(widget)
        self.check_status()

    def check_status(self):
        if not self.session.has_master:
            title, hint = "Tạo mật khẩu chính", "Mật khẩu chính"
        elif self.session.pin_available:
            title, hint = "Nhập mã PIN để mở khóa", "Mã PIN"
        else:
            title, hint = "Mở kho", "Mật khẩu chính"
        self.title_label.setText(title)
        self.password_input.setPlaceholderText(hint)

    def process_auth(self):
        text = self.password_input.text()
        if not text:
            return
        self.password_input.clear()
        if not self.session.has_master:
            if len(text) < 4:
                dialogs.warn(self, "Mật khẩu quá ngắn", "Hãy chọn mật khẩu dài hơn.")
                return
            self.session.create(text)
        elif self.session.pin_available:
            if not self.session.unlock_pin(text):
                left = MAX_PIN_ATTEMPTS - self.session.failed_pin_attempts
                self.notice.setText(f"Sai mã PIN, còn {left} lần." if left else
                                    "Sai mã PIN quá nhiều lần. Hãy dùng mật khẩu chính.")
                self.check_status()
        elif not self.session.unlock_password(text):
            self.notice.setText("Sai mật khẩu chính.")
