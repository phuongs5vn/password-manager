import webbrowser

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMenu, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from app import backup
from app.ui import dialogs
from app.ui.account_dialog import AccountDialog, category_label
from app.ui.recycle_bin import RecycleBinDialog
from app.ui.settings_dialog import SettingsDialog
from app.vault import VaultLocked


class DashboardView(QWidget):
    def __init__(self, session, autofill, clipboard, hotkey):
        super().__init__()
        self.session = session
        self.vault = session.vault
        self.autofill = autofill
        self.clipboard = clipboard
        self.hotkey = hotkey
        self.setWindowTitle("Password Manager")
        self.resize(800, 500)
        layout = QVBoxLayout(self)

        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("Tìm tài khoản…")
        self.search_bar.textChanged.connect(self.load_data)
        self.btn_settings = QPushButton("⚙️ Cài đặt")
        self.btn_settings.setStyleSheet("background-color: #444; font-weight: bold; padding: 8px;")
        self.btn_settings.clicked.connect(self.open_settings)
        self.btn_bin = QPushButton("🗑️ Thùng rác")
        self.btn_bin.setStyleSheet("background-color: #6c757d; font-weight: bold; padding: 8px;")
        self.btn_bin.clicked.connect(self.open_recycle_bin)
        self.btn_add = QPushButton("+ Thêm tài khoản")
        self.btn_add.setStyleSheet("background-color: #198754; font-weight: bold; padding: 8px;")
        self.btn_add.clicked.connect(self.add_account)
        top_layout = QHBoxLayout()
        for widget in (self.search_bar, self.btn_settings, self.btn_bin, self.btn_add):
            top_layout.addWidget(widget)

        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["ID", "Tên", "Username", "Danh mục", "Yêu thích", "Ghi chú"])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.hideColumn(0)
        self.table.itemDoubleClicked.connect(self.edit_account)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_context_menu)

        self.btn_copy_user = QPushButton("Chép username")
        self.btn_copy_user.clicked.connect(self.copy_username)
        self.btn_copy_pass = QPushButton("Chép mật khẩu")
        self.btn_copy_pass.clicked.connect(self.copy_password)
        self.btn_autofill = QPushButton()
        self.btn_autofill.clicked.connect(self.toggle_autofill)
        self.btn_delete = QPushButton("Xóa")
        self.btn_delete.setStyleSheet("background-color: #dc3545;")
        self.btn_delete.clicked.connect(self.delete_account)
        action_layout = QHBoxLayout()
        for button in (self.btn_copy_user, self.btn_copy_pass, self.btn_autofill, self.btn_delete):
            action_layout.addWidget(button)

        self.status = QLabel()
        self.status.setWordWrap(True)

        layout.addLayout(top_layout)
        layout.addWidget(self.table)
        layout.addLayout(action_layout)
        layout.addWidget(self.status)

        autofill.changed.connect(self.update_autofill_button)
        self.update_autofill_button()
        self.load_data()

    # ------------------------------------------------------------ hiển thị

    def load_data(self):
        query = self.search_bar.text().casefold()
        self.table.setRowCount(0)
        for account in self.vault.accounts():
            if query not in account.title.casefold() and query not in account.username.casefold():
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = (account.id, account.title, account.username, category_label(account.category),
                      "⭐" if account.is_favorite else "", account.note)
            for column, text in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(text))
            self.table.item(row, 4).setTextAlignment(Qt.AlignCenter)

    def set_status(self, text, alert=False):
        self.status.setText(text)
        if alert:
            QApplication.alert(self)  # nháy biểu tượng trên thanh taskbar, không cướp con trỏ

    def update_autofill_button(self):
        if not self.session.is_open:
            return
        if self.autofill.counting:
            text = f"Hủy tự điền ({self.autofill.remaining})"
        elif self.autofill.active:
            text = "Đang điền, bấm để dừng"
        else:
            text = f"Tự điền ({self.vault.setting('autofill_delay')} giây)"
        self.btn_autofill.setText(text)

    def wipe(self):
        """Bỏ mọi nội dung đang hiện, gọi khi khóa app."""
        self.autofill.changed.disconnect(self.update_autofill_button)
        self.search_bar.blockSignals(True)
        self.search_bar.clear()
        self.table.setRowCount(0)
        self.status.clear()

    # ------------------------------------------------------------ thao tác

    def selected_id(self):
        row = self.table.currentRow()
        return self.table.item(row, 0).text() if row >= 0 else None

    def _selected_or_warn(self):
        account_id = self.selected_id()
        if account_id is None:
            dialogs.warn(self, "Chưa chọn tài khoản", "Hãy chọn một tài khoản trong bảng trước.")
        return account_id

    def show_context_menu(self, position):
        account_id = self.selected_id()
        if account_id is None:
            return
        menu = QMenu(self)
        open_action = menu.addAction("Mở website")
        chosen = menu.exec(self.table.viewport().mapToGlobal(position))
        dialogs.dispose(menu)
        if chosen is open_action and self.session.is_open:
            self.open_website(account_id)

    def open_website(self, account_id):
        url = self.vault.get(account_id).url.strip()
        if not url:
            dialogs.info(self, "Chưa có địa chỉ", "Tài khoản này chưa có địa chỉ web.")
            return
        if not url.lower().startswith(("http://", "https://")):
            url = "https://" + url
        webbrowser.open(url)

    def add_account(self):
        if dialogs.run(AccountDialog(self.vault, parent=self)):
            self.load_data()

    def edit_account(self):
        account_id = self.selected_id()
        if account_id and dialogs.run(AccountDialog(self.vault, self.vault.get(account_id), self)):
            self.load_data()

    def delete_account(self):
        account_id = self._selected_or_warn()
        if account_id and dialogs.ask(self, "Xóa tài khoản", "Chuyển tài khoản này vào thùng rác?",
                                      "Chuyển vào thùng rác") and self.session.is_open:
            self.vault.set_deleted(account_id, True)
            self.load_data()

    def open_recycle_bin(self):
        dialogs.run(RecycleBinDialog(self.vault, self))
        if self.session.is_open:
            self.load_data()

    def copy_username(self):
        account_id = self._selected_or_warn()
        if account_id:
            self._copy(self.clipboard.copy_plain, self.vault.get(account_id).username,
                       "Đã chép username.")

    def copy_password(self):
        account_id = self._selected_or_warn()
        if account_id:
            self._copy(self.clipboard.copy_secret, self.vault.get(account_id).password,
                       "Đã chép mật khẩu. Clipboard sẽ tự xóa sau 20 giây.")

    def _copy(self, copy, text, message):
        try:
            copy(text)
            self.set_status(message)
        except Exception:
            self.set_status("Không chép được vì app khác đang giữ clipboard. Hãy thử lại.")

    # ------------------------------------------------------------- tự điền

    def toggle_autofill(self):
        if self.autofill.active:
            self.autofill.cancel()
            return
        account_id = self._selected_or_warn()
        if account_id:
            self._start_autofill(account_id)

    def autofill_from_hotkey(self):
        """Người dùng đang ở cửa sổ khác, nên chỉ báo ở dòng trạng thái, không mở hộp thoại."""
        if self.autofill.active:
            self.autofill.cancel()
        elif QApplication.activeModalWidget() is not None:
            return
        elif self.selected_id() is None:
            self.set_status("Hãy chọn một tài khoản trong bảng trước khi bấm phím tắt.", alert=True)
        else:
            self._start_autofill(self.selected_id())

    def _start_autofill(self, account_id):
        def credentials():
            account = self.vault.get(account_id)
            return account.username, account.password

        self.set_status("Hãy đặt con trỏ vào ô username của trang cần đăng nhập.")
        self.showMinimized()
        self.autofill.start(credentials, self.vault.setting("autofill_delay"),
                            self.vault.setting("human_typing"))

    # ------------------------------------------------------------- cài đặt

    def open_settings(self):
        # Nhả phím tắt khi mở Cài đặt, nếu không thì bấm phím đó trong ô đổi phím sẽ chạy tự điền
        self.hotkey.unregister()
        dialog = SettingsDialog(self.session, self._hotkey_free, self)
        dialog.export_requested.connect(self.export_data)
        dialog.import_requested.connect(self.import_data)
        dialogs.run(dialog)
        if self.session.is_open:
            self.register_hotkey()
            self.update_autofill_button()

    def _hotkey_free(self, text):
        free = self.hotkey.register(text)
        self.hotkey.unregister()
        return free

    def warn_about_damage(self):
        if self.vault.damaged:
            self.set_status(f"Có {self.vault.damaged} bản ghi bị hỏng nên không đọc được. "
                            "App giữ nguyên chúng trong file kho. Hãy khôi phục từ bản sao lưu nếu thiếu tài khoản.")

    def register_hotkey(self):
        text = self.vault.setting("hotkey")
        if not self.hotkey.register(text):
            self.set_status(f"Không dùng được phím tắt {text} vì app khác đang giữ. "
                            "Bạn có thể đổi phím trong Cài đặt.")

    # ------------------------------------------------------------- dữ liệu

    def export_data(self):
        file_path, _ = QFileDialog.getSaveFileName(self, "Xuất dữ liệu", "Vault_Export.json",
                                                   "File JSON (*.json)")
        if not file_path:
            return
        try:
            count = backup.export_json(self.vault, file_path)
        except VaultLocked:
            return
        except Exception as error:
            dialogs.warn(self, "Không xuất được", f"Đã xảy ra lỗi khi xuất file:\n{error}")
            return
        dialogs.warn(self, "Đã xuất dữ liệu",
                     f"Đã xuất {count} tài khoản.\n\nFile JSON này chứa mật khẩu chưa được mã hóa. "
                     "Hãy xóa nó ngay sau khi dùng xong.")

    def import_data(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Nhập dữ liệu", "", "File JSON (*.json)")
        if not file_path:
            return
        try:
            count = backup.import_json(self.vault, file_path)
        except VaultLocked:
            return
        except Exception as error:
            dialogs.warn(self, "Không nhập được", f"File không hợp lệ hoặc lỗi khi nhập:\n{error}")
            return
        self.load_data()
        dialogs.info(self, "Đã nhập", f"Đã nhập {count} tài khoản.")
