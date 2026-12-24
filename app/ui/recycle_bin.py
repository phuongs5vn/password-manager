from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from app.ui import dialogs
from app.vault import VaultLocked


class RecycleBinDialog(QDialog):
    def __init__(self, vault, parent=None):
        super().__init__(parent)
        self.vault = vault
        self.setWindowTitle("Thùng rác")
        self.setFixedSize(500, 350)
        self.setStyleSheet("background-color: #2d2d2d; color: white; QTableWidget {background-color: #1e1e1e;}")
        layout = QVBoxLayout(self)

        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["ID", "Tên", "Username"])
        self.table.hideColumn(0)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)

        self.btn_restore = QPushButton("♻️ Khôi phục")
        self.btn_restore.setStyleSheet("background-color: #198754; padding: 8px;")
        self.btn_restore.clicked.connect(self.restore_account)
        self.btn_delete = QPushButton("❌ Xóa vĩnh viễn")
        self.btn_delete.setStyleSheet("background-color: #dc3545; padding: 8px;")
        self.btn_delete.clicked.connect(self.delete_permanently)
        self.btn_empty = QPushButton("🗑️ Dọn sạch")
        self.btn_empty.setStyleSheet("background-color: #ffc107; color: black; padding: 8px;")
        self.btn_empty.clicked.connect(self.empty_bin)
        buttons = QHBoxLayout()
        for button in (self.btn_restore, self.btn_delete, self.btn_empty):
            buttons.addWidget(button)

        layout.addWidget(self.table)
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
            self.vault.set_deleted(account_id, False)
            self.load_data()

    def delete_permanently(self):
        account_id = self._selected_id()
        if account_id and dialogs.ask(self, "Xóa vĩnh viễn",
                                      "Xóa hẳn tài khoản này? Không thể hoàn tác.", "Xóa hẳn"):
            self._change(lambda: self.vault.delete(account_id))

    def empty_bin(self):
        if self.table.rowCount() and dialogs.ask(
                self, "Dọn thùng rác", "Xóa hẳn mọi thứ trong thùng rác? Không thể hoàn tác.", "Xóa hết"):
            self._change(self.vault.empty_trash)

    def _change(self, action):
        try:
            action()
            self.load_data()
        except VaultLocked:
            pass  # app vừa khóa trong lúc đang hỏi
