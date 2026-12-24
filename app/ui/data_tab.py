"""Mục Dữ liệu trong Cài đặt: sao lưu, xuất, nhập và xóa file kho cũ."""
from datetime import date
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QVBoxLayout, QWidget

from app import backup, legacy
from app.ui import dialogs
from app.ui.password_form import NewPasswordForm
from app.ui.widgets import Dialog, breakable, button, flow, label
from app.vault import VaultError, now


class BackupPasswordDialog(Dialog):
    def __init__(self, parent=None):
        super().__init__("Mật khẩu sao lưu", parent)
        self.form = NewPasswordForm(
            "Mật khẩu riêng cho bản sao lưu:",
            warning="Quên mật khẩu này thì không ai mở được bản sao lưu.")
        self.btn_next = button("Tiếp tục", self.save, "primary")
        self.btn_next.setDefault(True)
        self.body.addWidget(self.form)
        self.body.addWidget(self.btn_next)

    def save(self):
        problem = self.form.problem()
        if problem:
            dialogs.warn(self, "Mật khẩu chưa đạt", problem)
        else:
            self.accept()


class DataTab(QWidget):
    imported = Signal(bool)  # True nếu cài đặt cũng đổi theo

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.vault = session.vault
        self.btn_backup = button("Sao lưu mã hóa", lambda: self._guard(self.make_backup), "primary")
        self.btn_import = button("Nhập từ file", lambda: self._guard(self.import_file))
        self.btn_export = button("Xuất JSON không mã hóa", lambda: self._guard(self.export_json))
        self.old_file_note = label("", "danger", wrap=True)
        self.btn_delete_old = button("Xóa file kho cũ", lambda: self._guard(self.delete_old_file), "danger")
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addWidget(label("Bản sao lưu mã hóa gồm mọi tài khoản, nhật ký, ảnh và cài đặt, có mật khẩu riêng. "
                               "File JSON không mã hóa và không có ảnh. Nhập được cả hai loại.", "muted", wrap=True))
        layout.addWidget(flow(self.btn_backup, self.btn_import, self.btn_export))
        copy = self.vault.setting("upgrade_copy")
        self.copy_note = label(f"Bản sao của file kho trước khi đổi định dạng nằm ở {breakable(copy)}, mở bằng "
                               "mật khẩu chính của lúc đó. Thấy kho đủ dữ liệu rồi thì bạn có thể tự xóa file này.",
                               "muted", wrap=True)
        self.copy_note.setVisible(bool(copy) and Path(copy).is_file())
        for widget in (self.old_file_note, self.btn_delete_old, self.copy_note):
            layout.addWidget(widget)
        layout.addStretch()
        self.update_old_file()

    def _guard(self, action):
        dialogs.attempt(self, "Chưa thực hiện được", action)

    def update_old_file(self):
        path = legacy.old_file(self.vault)
        ready = bool(self.vault.setting("last_backup_at"))
        for widget in (self.old_file_note, self.btn_delete_old):
            widget.setVisible(path is not None)
        self.btn_delete_old.setEnabled(ready)
        self.old_file_note.setText(
            f"File kho cũ vẫn còn ở {breakable(path)} và đọc được mà không cần mật khẩu. "
            + ("Xem lại kho mới, thấy đủ dữ liệu rồi thì nên xóa file này." if ready else
               "Hãy tạo một bản sao lưu mã hóa trước, rồi nút xóa mới bấm được."))

    # ------------------------------------------------------------ sao lưu, xuất

    def make_backup(self):
        if dialogs.confirm_master(self, self.vault) is None:
            return
        dialog = BackupPasswordDialog(self)
        if not dialogs.run(dialog):
            return
        path = self._save_path("Lưu bản sao lưu", f"sao-luu-{date.today()}.pmbackup",
                               "Bản sao lưu mã hóa (*.pmbackup)")
        if not path:
            return
        saved = backup.write_backup(self.vault, path, dialog.form.password())
        text = f"Đã sao lưu và kiểm tra lại {saved.accounts} tài khoản, tính cả thùng rác."
        if saved.entries:
            text += f"\nBản sao lưu cũng có {saved.entries} mục nhật ký và {saved.photos} ảnh."
        if saved.broken_photos:
            text += f"\n\nCó {saved.broken_photos} ảnh hỏng trong kho nên không nằm trong bản sao lưu này."
        try:
            self.vault.set_settings(last_backup_at=now())
        except VaultError as error:  # bản sao lưu đã có thật, chỉ thiếu ngày sao lưu trong kho
            text += f"\n\nNhưng app chưa ghi được ngày sao lưu vào kho. {error}"
        self.update_old_file()
        if self.vault.damaged:
            text += f"\n\nCó {self.vault.damaged} bản ghi hỏng trong kho nên không nằm trong bản sao lưu này."
        dialogs.info(self, "Đã sao lưu", text)

    def export_json(self):
        if not dialogs.ask(self, "Xuất file không mã hóa",
                           "File JSON sẽ chứa mọi mật khẩu ở dạng đọc được. Ai mở được file là thấy hết. "
                           "Nếu chỉ muốn sao lưu thì hãy dùng Sao lưu mã hóa.\n\nFile có phần chữ của nhật ký "
                           "nhưng không có ảnh, và không gồm thùng rác.",
                           "Vẫn xuất"):
            return
        if dialogs.confirm_master(self, self.vault) is None:
            return
        path = self._save_path("Xuất JSON", "mat-khau.json", "File JSON (*.json)")
        if path:
            count = backup.export_json(self.vault, path)
            dialogs.info(self, "Đã xuất", f"Đã xuất {count} tài khoản. Hãy xóa file này ngay khi dùng xong.")

    def _save_path(self, title, name, kind):
        path, _ = QFileDialog.getSaveFileName(self, title, name, kind)
        return path

    # --------------------------------------------------------------------- nhập

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Nhập dữ liệu", "",
                                              "Bản sao lưu hoặc JSON (*.pmbackup *.json)")
        if not path:
            return
        try:
            imported = backup.read_file(path)
        except backup.NeedPassword:
            password = dialogs.ask_secret(self, "Mật khẩu sao lưu", "Nhập mật khẩu của bản sao lưu này:")
            if password is None:
                return
            imported = backup.read_file(path, password)
        duplicates, different = backup.count_duplicates(self.vault, imported.accounts)
        keep = False
        if duplicates:
            detail = (f"Trong đó {different} mục có mật khẩu hoặc ghi chú khác với bản trong kho. "
                      "Nếu bỏ qua thì mật khẩu và ghi chú khác đó không được nhập." if different else
                      "Mật khẩu và ghi chú của các mục trùng đều giống bản trong kho.")
            choice = dialogs.choose(
                self, "Có tài khoản trùng",
                f"{duplicates} trong {len(imported.accounts)} tài khoản trùng cả tên, username và địa chỉ web "
                f"với tài khoản đã có (tính cả thùng rác).\n\n{detail}\n\nApp không ghi đè tài khoản nào.",
                ["Bỏ qua mục trùng", "Giữ cả hai"])
            if choice is None:
                return
            keep = choice == 1
        before, entries = self.vault.settings(), len(self.vault.journal())
        count = backup.apply_import(self.vault, imported, keep)
        entries = len(self.vault.journal()) - entries
        self.imported.emit(self.vault.settings() != before)
        dialogs.info(self, "Đã nhập", f"Đã thêm {count} tài khoản, bỏ qua {len(imported.accounts) - count}."
                     + (f"\nĐã thêm {entries} mục nhật ký." if entries else ""))

    # -------------------------------------------------------------- file kho cũ

    def delete_old_file(self):
        if dialogs.confirm_master(self, self.vault) is None:
            return
        if dialogs.ask(self, "Xóa file kho cũ",
                       f"Xóa hẳn {breakable(legacy.old_file(self.vault))}?\n\nChỉ làm việc này khi bạn đã xem kho mới, "
                       "thấy đủ dữ liệu và đã cất bản sao lưu. Không thể hoàn tác.", "Xóa file cũ"):
            legacy.delete_old_file(self.vault)
            self.update_old_file()
            dialogs.info(self, "Đã xóa", "Đã xóa file kho cũ.")
