from PySide6.QtWidgets import QHBoxLayout, QTableWidgetItem

from app.ui import dialogs
from app.ui.links_form import deletion_warning
from app.ui.widgets import Dialog, account_table, button, card, label


class RecycleBinDialog(Dialog):
    def __init__(self, vault, parent=None):
        super().__init__("Thùng rác", parent)
        self.vault = vault
        self.resize(620, 420)
        layout = self.body
        self.table = account_table(("ID", "Tên", "Username"))
        self.btn_restore = button("Khôi phục", self.restore_account, "primary")
        self.btn_delete = button("Xóa vĩnh viễn", self.delete_permanently, "danger")
        self.btn_empty = button("Dọn sạch", self.empty_bin, "danger")
        buttons = QHBoxLayout()
        buttons.addWidget(self.btn_restore)
        buttons.addStretch()
        buttons.addWidget(self.btn_delete)
        buttons.addWidget(self.btn_empty)

        layout.addWidget(label("Thùng rác", "heading"))
        layout.addWidget(card(self.table), 1)
        layout.addLayout(buttons)
        self.load_data()

    def load_data(self):
        self.table.setRowCount(0)
        for row, account in enumerate(self.vault.accounts(deleted=True)):
            self.table.insertRow(row)
            for column, text in enumerate((account.id, account.title, account.username)):
                self.table.setItem(row, column, QTableWidgetItem(text))

    def _selected_id(self):
        row = self.table.currentRow()
        return self.table.item(row, 0).text() if row >= 0 else None

    def restore_account(self):
        account_id = self._selected_id()
        if account_id:
            self._change("Chưa khôi phục được", lambda: self.vault.set_deleted(account_id, False))

    def delete_permanently(self):
        account_id = self._selected_id()
        if account_id and dialogs.ask(self, "Xóa vĩnh viễn",
                                      "Xóa hẳn tài khoản này? Không thể hoàn tác."
                                      + deletion_warning(self.vault, [account_id]), "Xóa hẳn"):
            self._change("Chưa xóa được", lambda: self.vault.delete(account_id))

    def empty_bin(self):
        if self.table.rowCount() and dialogs.ask(
                self, "Dọn thùng rác", "Xóa hẳn mọi thứ trong thùng rác? Không thể hoàn tác."
                + deletion_warning(self.vault, [a.id for a in self.vault.accounts(deleted=True)]), "Xóa hết"):
            self._change("Chưa xóa được", self.vault.empty_trash)

    def _change(self, error_title, action):
        if dialogs.attempt(self, error_title, action):
            self.load_data()
