from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QLineEdit, QMenu

from app.ui import dialogs


class SecretLineEdit(QLineEdit):
    """Ô có thể hiện mật khẩu dạng chữ.

    Chép từ ô này đi qua copy_secret, để mật khẩu không vào lịch sử Win+V và tự xóa sau 20 giây.
    """

    def __init__(self, copy_secret, text="", parent=None):
        super().__init__(text, parent)
        self._copy_secret = copy_secret
        self.setProperty("role", "secret")

    def copy_selection(self, cut=False):
        # Đang che thì không cho chép, giống ô mật khẩu bình thường của Qt
        if self.echoMode() != QLineEdit.Normal or not self.hasSelectedText():
            return
        try:
            self._copy_secret(self.selectedText())
        except Exception:
            dialogs.warn(self, "Chưa chép được", "App khác đang giữ clipboard. Hãy thử lại.")
            return
        if cut and not self.isReadOnly():
            self.del_()

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Copy):
            self.copy_selection()
        elif event.matches(QKeySequence.Cut):
            self.copy_selection(cut=True)
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        # Menu sẵn có của Qt chép thẳng vào clipboard thường, nên phải thay bằng menu riêng
        menu = QMenu(self)
        copy = menu.addAction("Chép")
        copy.setEnabled(self.echoMode() == QLineEdit.Normal and self.hasSelectedText())
        paste = menu.addAction("Dán")
        paste.setEnabled(not self.isReadOnly())
        chosen = menu.exec(event.globalPos())
        if chosen is copy:
            self.copy_selection()
        elif chosen is paste:
            self.paste()
        dialogs.dispose(menu)
