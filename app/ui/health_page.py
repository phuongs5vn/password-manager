"""Trang Sức khỏe: mật khẩu trùng và mật khẩu yếu. Không hiện mật khẩu nào."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from app import health
from app.ui.widgets import button, card, clear_layout, label, page_header, scroll


class HealthPage(QWidget):
    def __init__(self, session, checker, edit):
        """edit(id) mở phần sửa tài khoản, trả về True nếu có lưu."""
        super().__init__()
        self.vault = session.vault
        self.checker = checker
        self.edit = edit
        self.results = QWidget()
        self.results_layout = QVBoxLayout(self.results)
        self.results_layout.setContentsMargins(0, 0, 10, 0)
        self.results_layout.setSpacing(6)
        self.note = label("", "muted", wrap=True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addLayout(page_header("Sức khỏe", "Mật khẩu cần sửa"))
        layout.addWidget(card(scroll(self.results)), 1)
        layout.addWidget(self.note)

    def load(self):
        accounts = self.vault.accounts()
        groups, weak = health.shared(accounts), self.checker.weak(accounts)
        clear_layout(self.results_layout)
        if groups:
            count = sum(map(len, groups))
            self._heading(f"Mật khẩu trùng ({count})", "Lộ ở một nơi là mất ở mọi nơi dùng chung. "
                                                       "Hãy đổi để mỗi nơi có một mật khẩu riêng.")
        for number, group in enumerate(groups, 1):
            self.results_layout.addWidget(label(f"Nhóm {number}: {len(group)} tài khoản dùng chung một mật khẩu", "muted",
                                                wrap=True))
            for account in group:
                self._row(account, account.username)
        if weak:
            self._heading(f"Mật khẩu yếu ({len(weak)})", "Nút Sinh trong phần sửa tạo được mật khẩu mạnh.")
        for account, score in weak:
            self._row(account, health.SCORE_LABELS[score])
        if not groups and not weak:
            self.results_layout.addWidget(label("Không thấy mật khẩu nào trùng hay yếu.", "heading"))
        self.results_layout.addStretch()
        checked = sum(bool(account.password) for account in accounts)
        self.note.setText(f"Đã xem {checked} mật khẩu ngay trên máy này, không tính thùng rác. Điểm mạnh yếu chỉ là ước lượng.")

    def _heading(self, title, text):
        self.results_layout.addWidget(label(title, "heading"))
        self.results_layout.addWidget(label(text, "soft", wrap=True))

    def _row(self, account, detail):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 2, 0, 4)
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(label(account.title, wrap=True))
        if detail:
            text.addWidget(label(detail, "muted", wrap=True))
        layout.addLayout(text, 1)
        edit = button("Sửa", lambda: self._edit(account.id), "chip")
        edit.setAccessibleName(f"Sửa {account.title}")
        layout.addWidget(edit, 0, Qt.AlignVCenter)
        self.results_layout.addWidget(row)

    def _edit(self, account_id):
        if self.edit(account_id) and self.vault.is_open:
            self.load()

    def wipe(self):
        """Gọi khi khóa app."""
        self.checker.forget()
        clear_layout(self.results_layout)
