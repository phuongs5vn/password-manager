from PySide6.QtWidgets import QFileDialog

from app import legacy
from app.ui import dialogs
from app.ui.password_form import NewPasswordForm, secret_field
from app.ui.widgets import Dialog, breakable, button, label
from app.vault import VaultError


class MigrationDialog(Dialog):
    """Hỏi mật khẩu cũ, mật khẩu mới rồi chuyển. Thành công thì kho mới nằm ở self.vault."""

    def __init__(self, path, destination, parent=None):
        super().__init__("Chuyển kho cũ", parent, width=480)
        self.path = path
        self.destination = destination
        self.vault = None
        intro = label(f"Kho cũ: {breakable(path)}\n\nApp chỉ đọc file này, không sửa và không xóa nó.", "soft", wrap=True)
        self.old_secret = secret_field()
        self.form = NewPasswordForm("Mật khẩu chính mới:")
        self.btn_migrate = button("Chuyển sang kho mới", self.migrate, "primary")
        self.btn_migrate.setDefault(True)
        layout = self.body
        for widget in (intro, label("Mật khẩu chính cũ (hoặc mã PIN cũ):"), self.old_secret,
                       self.form, self.btn_migrate):
            layout.addWidget(widget)

    def migrate(self):
        problem = self.form.problem()
        if problem:
            dialogs.warn(self, "Chưa chuyển được", problem)
            return
        try:
            self.vault = legacy.migrate(self.path, self.old_secret.text(), self.form.password(),
                                        self.destination)
        except (VaultError, OSError) as error:
            dialogs.warn(self, "Chưa chuyển được", f"{error}\n\nKho cũ vẫn còn nguyên, chưa có gì thay đổi.")
            return
        active, trashed = len(self.vault.accounts()), len(self.vault.accounts(deleted=True))
        dialogs.info(
            self, "Đã chuyển xong",
            f"Đã chuyển và kiểm tra lại {active} tài khoản, cùng {trashed} mục trong thùng rác.\n\n"
            f"LƯU Ý: file cũ vẫn còn ở {breakable(self.path)} và ai có file đó cũng đọc được mật khẩu mà không cần "
            "mật khẩu chính. Hãy xem lại kho mới và tạo một bản sao lưu mã hóa, rồi xóa file cũ trong "
            "Cài đặt, mục Dữ liệu.\n\n"
            "Mã PIN cũ không chuyển sang. Bạn có thể đặt mã PIN mới trong Cài đặt, mục Bảo mật.")
        self.accept()


def choose_file(parent):
    """Chọn kho cũ bằng tay. Trả về None nếu hủy hoặc file không đúng loại."""
    path, _ = QFileDialog.getOpenFileName(parent, "Chọn file kho cũ", "", "File kho (*.db);;Mọi file (*)")
    if not path:
        return None
    if not legacy.is_legacy(path):
        dialogs.warn(parent, "Không đúng loại file", "File này không phải kho của bản cũ, hoặc không đọc được.")
        return None
    return path
