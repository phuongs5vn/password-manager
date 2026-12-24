"""Trang Kho: tìm, lọc, xem và làm việc với tài khoản."""
import webbrowser

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QLineEdit, QMenu, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from app.ui import dialogs
from app.ui.account_dialog import CATEGORIES, AccountDialog, category_label
from app.ui.recycle_bin import RecycleBinDialog
from app.ui.widgets import Choices, account_table, button, card, flow, page_header

COLUMNS = ("ID", "Tên", "Username", "Danh mục", "Yêu thích", "Ghi chú")


class VaultPage(QWidget):
    def __init__(self, session, autofill, clipboard, say):
        """say(text) hiện một câu ở dòng trạng thái của cửa sổ chính."""
        super().__init__()
        self.session = session
        self.vault = session.vault
        self.autofill = autofill
        self.clipboard = clipboard
        self.say = say
        self.category = None  # None là tất cả

        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("Tìm theo tên, username hoặc URL")
        self.search_bar.setToolTip("Ctrl+K")
        self.search_bar.textChanged.connect(self.load_table)
        self.btn_add = button("Thêm tài khoản", self.add_account, "primary")
        self.btn_bin = button("Thùng rác", self.open_recycle_bin)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(self.search_bar, 1)
        top.addWidget(self.btn_add)
        top.addWidget(self.btn_bin)

        self.chips = flow()
        self.chip_group = Choices()

        self.table = account_table(COLUMNS)
        for column in (3, 4):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeToContents)
        self.table.cellActivated.connect(lambda *cell: self.edit_account())  # bấm đúp hoặc Enter
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_context_menu)

        self.btn_edit = button("Sửa", self.edit_account)
        self.btn_copy_user = button("Chép username", self.copy_username)
        self.btn_copy_pass = button("Chép mật khẩu", self.copy_password)
        self.btn_autofill = button("", self.toggle_autofill)
        self.btn_delete = button("Xóa", self.delete_account, "danger")
        actions = QHBoxLayout()
        actions.setSpacing(12)
        for widget in (self.btn_edit, self.btn_copy_user, self.btn_copy_pass, self.btn_autofill):
            actions.addWidget(widget)
        actions.addStretch()
        actions.addWidget(self.btn_delete)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addLayout(page_header("Kho của bạn", "Tài khoản đang giữ"))
        layout.addLayout(top)
        layout.addWidget(self.chips)
        layout.addWidget(card(self.table), 1)
        layout.addLayout(actions)

        autofill.changed.connect(self.update_autofill_button)
        self.update_autofill_button()
        self.load_data()

    # ------------------------------------------------------------ hiển thị

    def load_data(self):
        """Gọi sau mỗi lần dữ liệu trong kho thay đổi."""
        self._load_chips()
        self.load_table()

    def _load_chips(self):
        used = {account.category for account in self.vault.accounts()}
        if self.category not in used:
            self.category = None
        self.chip_group.clear()
        order = [c for c in CATEGORIES if c in used] + sorted(used - set(CATEGORIES))
        for category in [None, *order]:
            text = "Tất cả" if category is None else category_label(category) or "Chưa chọn"
            chip = button(text, lambda c=category: self.show_category(c), "chip", checkable=True)
            chip.setChecked(category == self.category)
            self.chips.layout().addWidget(self.chip_group.add(chip))
        self.chips.setVisible(len(order) > 1)

    def show_category(self, category):
        self.category = category
        self.load_table()

    def load_table(self):
        query = self.search_bar.text().strip().casefold()
        selected = self.selected_id()
        self.table.setRowCount(0)
        for account in self.vault.accounts():
            if self.category is not None and account.category != self.category:
                continue
            if not any(query in text.casefold() for text in (account.title, account.username, account.url)):
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = (account.id, account.title, account.username, category_label(account.category),
                      "★" if account.is_favorite else "", account.note)
            for column, text in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(text))
            self.table.item(row, 4).setTextAlignment(Qt.AlignCenter)
            if account.id == selected:
                self.table.setCurrentCell(row, 1)

    def focus_search(self):
        self.search_bar.setFocus()
        self.search_bar.selectAll()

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
        if dialogs.run(AccountDialog(self.vault, self.clipboard.copy_secret, parent=self)):
            self.load_data()

    def edit_account(self):
        account_id = self._selected_or_warn()
        if account_id and dialogs.run(AccountDialog(self.vault, self.clipboard.copy_secret,
                                                    self.vault.get(account_id), self)):
            self.load_data()

    def delete_account(self):
        account_id = self._selected_or_warn()
        if (account_id
                and dialogs.ask(self, "Xóa tài khoản", "Chuyển tài khoản này vào thùng rác?",
                                "Chuyển vào thùng rác")
                and dialogs.attempt(self, "Chưa xóa được", lambda: self.vault.set_deleted(account_id, True))):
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
            self.say(message)
        except Exception:
            self.say("Không chép được vì app khác đang giữ clipboard. Hãy thử lại.")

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
        elif self.selected_id() is None:
            self.say("Hãy chọn một tài khoản trong bảng trước khi bấm phím tắt.")
        else:
            self._start_autofill(self.selected_id())

    def _start_autofill(self, account_id):
        def credentials():
            account = self.vault.get(account_id)
            return account.username, account.password

        self.say("Hãy đặt con trỏ vào ô username của trang cần đăng nhập.")
        self.window().showMinimized()
        self.autofill.start(credentials, self.vault.setting("autofill_delay"),
                            self.vault.setting("human_typing"))
