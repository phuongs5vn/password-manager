"""Bảng chọn tài khoản hiện ra khi app chưa chắc nên điền tài khoản nào."""
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QCheckBox, QLineEdit, QListWidget, QListWidgetItem

from app import matching
from app.ui.widgets import Dialog, button, label

MAX_TITLE = 90


class Chooser(Dialog):
    def __init__(self, accounts, found, target):
        """found là các tài khoản khớp. Gõ vào ô tìm thì tìm trong mọi tài khoản."""
        super().__init__("Chọn tài khoản để điền", width=480)
        self.setWindowFlag(Qt.WindowStaysOnTopHint)  # đang ở cửa sổ khác nên phải nổi lên trên
        self._accounts = {account.id: account for account in accounts}
        self._found = found

        self.title_label = label(f"Cửa sổ: {_short(target.window.title) or 'không có tiêu đề'}", "soft", wrap=True)
        site = matching.site_name(target.url) if target.url else ""
        self.site_label = label(f"Trang: {site}", "soft", wrap=True)
        self.site_label.setVisible(bool(site))
        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("Tìm tài khoản khác")
        self.search_bar.textChanged.connect(self.load)
        self.search_bar.installEventFilter(self)
        self.list = QListWidget()
        self.list.itemActivated.connect(lambda item: self.accept())
        self.empty = label("", "muted", wrap=True)
        self.remember = QCheckBox(f"Ghi nhớ cho chương trình này ({target.program})")
        self.remember.setVisible(matching.can_remember(target.program, target.url))
        self.btn_fill = button("Điền", self.accept, "primary")
        self.btn_fill.setDefault(True)
        for widget in (self.title_label, self.site_label, self.search_bar, self.list, self.empty,
                       self.remember, self.btn_fill):
            self.body.addWidget(widget)
        self.load()
        self.search_bar.setFocus()

    def load(self):
        query = self.search_bar.text().strip().casefold()
        accounts = self._found
        if query:
            accounts = [a for a in self._accounts.values()
                        if any(query in text.casefold() for text in (a.title, a.username, a.url))]
        self.list.clear()
        for account in accounts:
            item = QListWidgetItem(f"{account.title}\n{account.username or 'không có username'}")
            item.setData(Qt.UserRole, account.id)
            self.list.addItem(item)
        self.list.setCurrentRow(0)
        self.list.setVisible(bool(accounts))
        self.empty.setVisible(not accounts)
        self.empty.setText("Không tìm thấy tài khoản nào." if query else
                           "Không có tài khoản nào khớp với cửa sổ này. Gõ tên để tìm.")
        self.btn_fill.setEnabled(bool(accounts))

    def selected(self):
        item = self.list.currentItem()
        return self._accounts[item.data(Qt.UserRole)] if item else None

    def accept(self):
        if self.selected() is not None:
            super().accept()

    def showEvent(self, event):
        super().showEvent(event)
        self.raise_()
        self.activateWindow()

    def eventFilter(self, watched, event):
        # Con trỏ nằm trong ô tìm nhưng phím mũi tên vẫn đổi dòng đang chọn
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down) and self.list.count():
            step = 1 if event.key() == Qt.Key_Down else -1
            self.list.setCurrentRow((self.list.currentRow() + step) % self.list.count())
            return True
        return super().eventFilter(watched, event)


def _short(title):
    title = title.replace("\u200b", "").strip()
    return title if len(title) <= MAX_TITLE else title[:MAX_TITLE] + "…"
