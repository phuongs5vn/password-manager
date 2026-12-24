from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from app import legacy
from app.ui import dialogs
from app.ui.migration_dialog import MigrationDialog, choose_file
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
        self.title_label = _heading("")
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
        layout = QVBoxLayout(self)
        for widget in (self.title_label, self.notice, self.password_input, self.btn_submit):
            layout.addWidget(widget)
        self.check_status()

    def check_status(self):
        by_pin = self.session.pin_available
        self.title_label.setText("Nhập mã PIN để mở khóa" if by_pin else "Mở kho")
        self.password_input.setPlaceholderText("Mã PIN" if by_pin else "Mật khẩu chính")

    def process_auth(self):
        text = self.password_input.text()
        if not text:
            return
        self.password_input.clear()
        try:
            if self.session.pin_available:
                if not self.session.unlock_pin(text):
                    left = self.session.pin_attempts_left
                    self.notice.setText(f"Sai mã PIN, còn {left} lần." if left else
                                        "Sai mã PIN quá nhiều lần. Hãy dùng mật khẩu chính.")
            elif not self.session.unlock_password(text):
                self.notice.setText("Sai mật khẩu chính.")
        except VaultError as error:
            self.notice.setText(str(error))
        if not self.session.is_open:
            self.check_status()  # phần PIN có thể vừa bị bỏ


class WelcomeView(QWidget):
    """Màn hình khi chưa có kho."""

    def __init__(self, session, notice=""):
        super().__init__()
        self.session = session
        self.setWindowTitle("Password Manager")
        self.setMinimumWidth(440)
        self.notice = QLabel(notice)
        self.notice.setWordWrap(True)
        self.notice.setVisible(bool(notice))
        self.form = NewPasswordForm("Mật khẩu chính:")
        self.btn_create = QPushButton("Tạo kho mới")
        self.btn_create.clicked.connect(self.create)
        self.legacy_path = legacy.find()
        self.btn_migrate = QPushButton("Chuyển kho cũ này sang")
        self.btn_migrate.clicked.connect(lambda: self.migrate(self.legacy_path))
        self.btn_choose = QPushButton("Chuyển từ một file kho cũ khác…")
        self.btn_choose.clicked.connect(lambda: self.migrate(choose_file(self)))
        found = QLabel(f"Tìm thấy kho của bản cũ tại:\n{self.legacy_path}")
        found.setWordWrap(True)

        layout = QVBoxLayout(self)
        if self.legacy_path:
            for widget in (_heading("Chuyển kho cũ"), found, self.btn_migrate):
                layout.addWidget(widget)
        for widget in (_heading("Tạo kho mới"), self.notice, self.form, self.btn_create, self.btn_choose):
            layout.addWidget(widget)

    def migrate(self, path):
        if path is None or not dialogs.attempt(self, "Chưa chuyển được", lambda: legacy.check_readable(path)):
            return
        dialog = MigrationDialog(path, self.session.vault.path, self)
        if dialogs.run(dialog):
            self.session.adopt(dialog.vault)

    def create(self):
        if self.legacy_path and not dialogs.ask(
                self, "Tạo kho trống?", "App đã tìm thấy kho cũ của bạn. Nếu tạo kho mới thì kho này sẽ trống, "
                "và app không tự mời chuyển kho cũ nữa.", "Vẫn tạo kho trống"):
            return
        problem = self.form.problem()
        if problem:
            dialogs.warn(self, "Chưa tạo được kho", problem)
            return
        if dialogs.attempt(self, "Chưa tạo được kho", lambda: self.session.create(self.form.password())):
            self.form.clear()
