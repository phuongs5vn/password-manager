"""Thẻ nhỏ "Việc tuần này" trong trang Kho."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout

from app import weekly
from app.ui import dialogs
from app.ui.widgets import button, label
from app.vault import VaultError


class WeeklyCard(QFrame):
    def __init__(self, session, checker, edit, say):
        """edit(id, links) mở phần sửa. links=True thì mở thẳng phần Đường vào."""
        super().__init__()
        self.setProperty("role", "card")
        self.vault = session.vault
        self.checker = checker
        self.edit = edit
        self.say = say
        self.task = None
        self.state = {}
        self.title = label("", wrap=True)
        self.reason = label("", "muted", wrap=True)
        self.btn_done = button("Đã làm", self.done, "chip")
        self.btn_later = button("Để sau", self.later, "chip")
        text = QVBoxLayout()
        text.setSpacing(1)
        for widget in (label("/ Việc tuần này", "label"), self.title, self.reason):
            text.addWidget(widget)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 10, 18, 10)
        layout.setSpacing(8)
        layout.addLayout(text, 1)
        layout.addWidget(self.btn_done, 0, Qt.AlignVCenter)
        layout.addWidget(self.btn_later, 0, Qt.AlignVCenter)

    def load(self):
        """Gọi sau mỗi lần dữ liệu trong kho thay đổi."""
        self.situation = weekly.Situation(self.vault.accounts(), self.vault.anchors(), self.checker)
        saved = self.vault.weekly()
        self.state, self.task = weekly.current(saved, self.situation, weekly.monday())
        if self.state != saved:
            try:
                self.vault.set_weekly(self.state)
            except VaultError:
                pass  # chưa lưu được thì lần sau chọn lại, không đáng để báo lỗi ngay lúc mở kho
        self.setVisible(self.task is not None)
        if self.task is None:
            return
        self.title.setText(self.situation.title(self.task))
        self.reason.setText(self.situation.reason(self.task) if self._still_there() else
                            "Dữ liệu trong kho cho thấy việc này đã xong. Bấm Đã làm để kết thúc.")

    def _still_there(self):
        return self.situation.has(self.task.problem, self.task.account_id)

    def done(self):
        if self._still_there():
            account_id = self.task.account_id
            if dialogs.choose(self.window(), "Cập nhật giúp app nhé",
                              f"{self.situation.reason(self.task)}\n\nĐó là theo dữ liệu đang có trong kho. "
                              "Nếu bạn đã làm ở trang web rồi thì chỉ cần cập nhật lại tài khoản này.",
                              ["Mở phần sửa"]) == 0 and self.vault.is_open:
                self.edit(account_id, self.task.problem not in ("shared", "weak"))
            if not self.vault.is_open or self.task is None or self._still_there():
                return
        self._close(weekly.close(self.state), "Xong việc tuần này. Tuần sau app sẽ gợi ý việc khác.")

    def later(self):
        self._close(weekly.snooze(self.state), "Đã để sau. Bốn tuần tới app không nhắc lại việc này.")

    def _close(self, state, message):
        if dialogs.attempt(self.window(), "Chưa lưu được", lambda: self.vault.set_weekly(state)):
            self.load()
            self.say(message)

    def wipe(self):
        """Gọi khi khóa app."""
        self.title.clear()
        self.reason.clear()
