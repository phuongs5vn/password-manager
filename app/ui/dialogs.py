"""Hộp thoại dùng chung, nút bấm bằng tiếng Việt."""
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QLabel, QLineEdit,
                               QMessageBox, QVBoxLayout)

from app.vault import VaultError, VaultLocked


def dispose(widget):
    """Hủy hộp thoại đã đóng. Tách khỏi cửa sổ cha trước, để Python và Qt không cùng giữ nó."""
    widget.setParent(None)
    widget.deleteLater()


def _message(parent, icon, title, text):
    box = QMessageBox(icon, title, text, parent=parent)
    box.addButton("Đóng", QMessageBox.AcceptRole)
    box.exec()
    dispose(box)


def info(parent, title, text):
    _message(parent, QMessageBox.Information, title, text)


def warn(parent, title, text):
    _message(parent, QMessageBox.Warning, title, text)


def attempt(parent, title, action):
    """Chạy một việc ghi dữ liệu. Lỗi thì báo và trả về False, để nơi gọi giữ nguyên hộp thoại."""
    try:
        action()
    except VaultLocked:
        return False  # app vừa khóa trong lúc đang hỏi, mọi hộp thoại đã đóng
    except (VaultError, OSError) as error:
        warn(parent, title, str(error))
        return False
    return True


def ask(parent, title, text, yes="Đồng ý", no="Hủy"):
    """Trả về True khi bấm nút đồng ý. Bị đóng vì bất kỳ lý do gì cũng tính là không."""
    box = QMessageBox(QMessageBox.Question, title, text, parent=parent)
    accept = box.addButton(yes, QMessageBox.AcceptRole)
    refuse = box.addButton(no, QMessageBox.RejectRole)
    box.setDefaultButton(refuse)
    box.setEscapeButton(refuse)
    box.exec()
    chosen = box.clickedButton() is accept
    dispose(box)
    return chosen


def choose(parent, title, text, options):
    """Trả về số thứ tự lựa chọn, None nếu hủy hoặc bị đóng."""
    box = QMessageBox(QMessageBox.Question, title, text, parent=parent)
    buttons = [box.addButton(option, QMessageBox.AcceptRole) for option in options]
    cancel = box.addButton("Hủy", QMessageBox.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    clicked = box.clickedButton()
    dispose(box)
    return next((i for i, button in enumerate(buttons) if button is clicked), None)


def ask_secret(parent, title, label):
    """Hỏi mật khẩu hoặc PIN. Trả về None nếu bị hủy."""
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    field = QLineEdit()
    field.setEchoMode(QLineEdit.Password)
    buttons = QDialogButtonBox()
    buttons.addButton("Tiếp tục", QDialogButtonBox.AcceptRole)
    buttons.addButton("Hủy", QDialogButtonBox.RejectRole)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout = QVBoxLayout(dialog)
    prompt = QLabel(label)
    prompt.setWordWrap(True)
    layout.addWidget(prompt)
    layout.addWidget(field)
    layout.addWidget(buttons)
    dialog.setMinimumWidth(360)
    accepted = dialog.exec() == QDialog.Accepted
    text = field.text()
    field.clear()
    dispose(dialog)
    return text if accepted else None


def confirm_master(parent, vault):
    """Hỏi lại mật khẩu chính. Trả về mật khẩu nếu đúng, None nếu sai, bị hủy hoặc app đã khóa."""
    password = ask_secret(parent, "Xác nhận", "Nhập lại mật khẩu chính để tiếp tục:")
    if password is None:
        return None
    try:
        if vault.verify_password(password):
            return password
    except VaultLocked:
        return None
    except VaultError as error:
        warn(parent, "Chưa kiểm tra được mật khẩu", str(error))
        return None
    warn(parent, "Sai mật khẩu", "Mật khẩu chính chưa đúng.")
    return None


def run(dialog):
    """Mở hộp thoại rồi hủy nó, để ô mật khẩu không nằm lại trong bộ nhớ."""
    accepted = dialog.exec() == QDialog.Accepted
    dispose(dialog)
    return accepted


def close_all():
    """Đóng mọi menu và hộp thoại đang mở, kể cả hộp thoại lồng nhau."""
    for _ in range(20):
        popup = QApplication.activePopupWidget()
        if popup is None:
            break
        popup.close()
    for widget in QApplication.topLevelWidgets():
        if isinstance(widget, QDialog) and widget.isVisible():
            widget.reject()
