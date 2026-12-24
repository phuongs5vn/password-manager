"""Màn hình khóa và màn hình tạo kho, cùng nằm trên cảnh trăng nước."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QHBoxLayout, QVBoxLayout, QWidget

from app import legacy
from app.ui import dialogs, theme
from app.ui.migration_dialog import MigrationDialog, choose_file
from app.ui.password_form import NewPasswordForm, secret_field
from app.ui.scene import SceneWindow
from app.ui.widgets import APP_NAME, breakable, button, card, label, scroll, seal
from app.vault import VaultError

WINDOW_SIZE = (1000, 660)
MINIMUM_SIZE = (720, 480)


def _centered(widget):
    row = QHBoxLayout()
    row.addStretch()
    row.addWidget(widget)
    row.addStretch()
    return row


def _brand():
    column = QVBoxLayout()
    column.setSpacing(10)
    column.addLayout(_centered(seal(big=True)))
    name = label(APP_NAME, "title")
    name.setAlignment(Qt.AlignCenter)
    column.addWidget(name)
    return column


class LoginView(SceneWindow):
    """Màn hình khóa."""

    def __init__(self, session, notice=""):
        super().__init__()
        self.session = session
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(*MINIMUM_SIZE)
        self.resize(*WINDOW_SIZE)
        self.title_label = label("", "label")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.notice = label(notice, "soft", wrap=True)
        self.notice.setAlignment(Qt.AlignCenter)
        self.password_input = secret_field()
        self.password_input.returnPressed.connect(self.process_auth)
        self.btn_submit = button("Mở khóa", self.process_auth, "primary")

        column = QWidget()
        column.setFixedWidth(360)
        layout = QVBoxLayout(column)
        layout.setSpacing(12)
        layout.addLayout(_brand())
        for widget in (self.title_label, self.password_input, self.btn_submit, self.notice):
            layout.addWidget(widget)
        outer = QVBoxLayout(self)
        outer.addStretch(3)
        outer.addLayout(_centered(column))
        outer.addStretch(4)
        self.password_input.setFocus()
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


class WelcomeView(SceneWindow):
    """Màn hình khi chưa có kho."""

    def __init__(self, session, notice=""):
        super().__init__()
        self.session = session
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(*MINIMUM_SIZE)
        self.resize(*WINDOW_SIZE)
        self.notice = label(notice, "soft", wrap=True)
        self.notice.setVisible(bool(notice))
        self.form = NewPasswordForm("Mật khẩu chính:")
        self.btn_create = button("Tạo kho mới", self.create, "primary")
        self.legacy_path = legacy.find()
        self.btn_migrate = button("Chuyển kho cũ này sang", lambda: self.migrate(self.legacy_path), "primary")
        self.btn_choose = button("Chuyển từ một file kho cũ khác…", lambda: self.migrate(choose_file(self)))

        parts = []
        if self.legacy_path:
            self.btn_create.setProperty("variant", "")  # lúc này việc nên làm trước là chuyển kho cũ
            parts += [label("Chuyển kho cũ", "heading"),
                      label(f"Tìm thấy kho của bản cũ tại:\n{breakable(self.legacy_path)}", "soft", wrap=True),
                      self.btn_migrate]
        parts += [label("Tạo kho mới", "heading"), self.notice, self.form, self.btn_create, self.btn_choose]
        panel = card(*parts, margins=(28, 22, 28, 24))
        panel.layout().setSpacing(12)
        panel.setFixedWidth(480)
        shadow = QGraphicsDropShadowEffect(blurRadius=40, xOffset=0, yOffset=12, color=theme.color("text", 0))
        shadow.setColor(Qt.black)
        panel.setGraphicsEffect(shadow)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)
        layout.addStretch()
        layout.addLayout(_brand())
        layout.addLayout(_centered(panel))
        layout.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll(content))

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
