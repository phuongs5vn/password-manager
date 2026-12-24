"""Phần Đường vào của tài khoản và hộp thoại quản lý điểm tựa."""
from collections import Counter

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout,
                               QWidget)

from app.ui import dialogs
from app.ui.widgets import Dialog, Dropdown, button, clear_layout, flow, label
from app.vault import Anchor

ANCHOR_LABELS = {"sim": "SIM", "device": "Thiết bị"}
MAX_NAMED = 5


def link_names(vault):
    """Tên để hiện của mọi tài khoản và điểm tựa. Tên trùng nhau thì kèm username."""
    accounts = vault.all_accounts()
    count = Counter(account.title for account in accounts)
    names = {anchor.id: anchor.name for anchor in vault.anchors()}
    for account in accounts:
        name = account.title
        if count[name] > 1 and account.username:
            name += f" ({account.username})"
        names[account.id] = name + (" (thùng rác)" if account.is_deleted else "")
    return names


def join_names(names):
    names = list(names)
    text = ", ".join(names[:MAX_NAMED])
    return text + (f" và {len(names) - MAX_NAMED} mục khác" if len(names) > MAX_NAMED else "")


def deletion_warning(vault, ids):
    """Câu báo trước khi xóa hẳn: nhật ký nào mất theo và những tài khoản nào sẽ mất liên kết."""
    ids = list(ids)
    text = ""
    entries, photos = vault.journal_size(ids)
    if entries:
        text += f"\n\n{entries} mục nhật ký{f' và {photos} ảnh' if photos else ''} cũng mất theo."
    linked = vault.linked_to(ids)
    if linked:
        text += (f"\n\n{len(linked)} tài khoản khác có Đường vào trỏ tới mục bị xóa: "
                 f"{join_names(account.title for account in linked)}. Các liên kết đó sẽ được gỡ.")
    return text


class LinkPicker(QWidget):
    """Các mục đã chọn hiện thành nút, bấm vào thì bỏ. Thêm mục khác bằng ô chọn bên dưới."""

    def __init__(self, title, chosen):
        super().__init__()
        self.title = title
        self.chosen = list(chosen)
        self._names = {}
        self._options = []
        self.chips = flow()
        self.dropdown = Dropdown()
        self.btn_add = button("Thêm", self._add)
        row = QHBoxLayout()
        row.addWidget(self.dropdown, 1)
        row.addWidget(self.btn_add)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(label(title, "muted", wrap=True))
        layout.addWidget(self.chips)
        layout.addLayout(row)

    def set_options(self, options, names):
        self._options, self._names = options, names
        self._show()

    def value(self):
        return tuple(self.chosen)

    def _add(self):
        if self.dropdown.currentData():
            self.chosen.append(self.dropdown.currentData())
            self._show()

    def _remove(self, item_id):
        self.chosen.remove(item_id)
        self._show()

    def _show(self):
        self.chosen = [item_id for item_id in self.chosen if item_id in self._names]
        clear_layout(self.chips.layout())
        for item_id in self.chosen:
            chip = button(f"{self._names[item_id]}  ×", lambda i=item_id: self._remove(i), "chip")
            chip.setAccessibleName(f"Bỏ {self._names[item_id]} khỏi {self.title}")
            self.chips.layout().addWidget(chip)
        self.chips.setVisible(bool(self.chosen))
        self.dropdown.clear()
        for item_id in self._options:
            if item_id not in self.chosen:
                self.dropdown.addItem(self._names[item_id], item_id)
        empty = self.dropdown.count() == 0
        if empty:
            self.dropdown.addItem("Không còn gì để thêm", None)
        self.dropdown.setEnabled(not empty)
        self.btn_add.setEnabled(not empty)


class LinksForm(QWidget):
    def __init__(self, vault, account):
        super().__init__()
        self.vault = vault
        self._account_id = account.id
        self.has_password = QCheckBox("Đăng nhập được bằng mật khẩu")
        self.has_password.setChecked(account.has_password)
        self.sign_in_with = LinkPicker("Đăng nhập bằng tài khoản khác, ví dụ Google", account.sign_in_with)
        self.second_factors = LinkPicker("Nơi nhận mã 2FA, có một trong số này là đủ", account.second_factors)
        self.has_backup_codes = QCheckBox("Đã cất mã dự phòng 2FA")
        self.has_backup_codes.setChecked(account.has_backup_codes)
        self.recovery = LinkPicker("Email hoặc SIM dùng để khôi phục", account.recovery)
        self.btn_anchors = button("Sửa điểm tựa (SIM, thiết bị)", self._edit_anchors)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 10, 0)
        layout.setSpacing(12)
        for widget in (self.has_password, self.sign_in_with, self.second_factors, self.has_backup_codes,
                       self.recovery, self.btn_anchors):
            layout.addWidget(widget)
        layout.addStretch()
        self.load_options()

    def load_options(self):
        names = link_names(self.vault)
        accounts = [a.id for a in self.vault.accounts() if a.id != self._account_id]
        anchors = [a.id for a in self.vault.anchors()]
        self.sign_in_with.set_options(accounts, names)
        self.second_factors.set_options(anchors + accounts, names)
        self.recovery.set_options(accounts + anchors, names)

    def values(self):
        return {"has_password": self.has_password.isChecked(), "sign_in_with": self.sign_in_with.value(),
                "second_factors": self.second_factors.value(), "recovery": self.recovery.value(),
                "has_backup_codes": self.has_backup_codes.isChecked()}

    def _edit_anchors(self):
        dialogs.run(AnchorsDialog(self.vault, self))
        if self.vault.is_open:
            self.load_options()


class AnchorsDialog(Dialog):
    """Thêm, đổi tên và xóa SIM hay thiết bị."""

    def __init__(self, vault, parent=None):
        super().__init__("Điểm tựa", parent)
        self.vault = vault
        self.list = QListWidget()
        self.list.setMinimumHeight(150)
        self.list.currentItemChanged.connect(lambda *items: self._show_current())
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Ví dụ: SIM Viettel, Điện thoại")
        self.kind_input = Dropdown((text, kind) for kind, text in ANCHOR_LABELS.items())
        self.btn_add = button("Thêm mới", self.add, "primary")
        self.btn_add.setDefault(True)
        self.btn_rename = button("Lưu sửa đổi", self.rename)
        self.btn_delete = button("Xóa", self.delete, "danger")
        fields = QHBoxLayout()
        fields.addWidget(self.name_input, 1)
        fields.addWidget(self.kind_input)
        buttons = QHBoxLayout()
        for widget in (self.btn_add, self.btn_rename):
            buttons.addWidget(widget)
        buttons.addStretch()
        buttons.addWidget(self.btn_delete)
        self.body.addWidget(label("Điểm tựa là SIM hoặc thiết bị mà các tài khoản dựa vào để nhận mã hay khôi phục.",
                                  "soft", wrap=True))
        self.body.addWidget(self.list, 1)
        self.body.addLayout(fields)
        self.body.addLayout(buttons)
        self.load()
        self.name_input.setFocus()

    def load(self, select=None):
        self.list.clear()
        for anchor in self.vault.anchors():
            item = QListWidgetItem(f"{anchor.name}  ·  {ANCHOR_LABELS[anchor.kind]}")
            item.setData(Qt.UserRole, anchor)
            self.list.addItem(item)
            if anchor.id == select:
                self.list.setCurrentItem(item)
        self._show_current()

    def current(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _show_current(self):
        anchor = self.current()
        self.btn_rename.setEnabled(anchor is not None)
        self.btn_delete.setEnabled(anchor is not None)
        if anchor:
            self.name_input.setText(anchor.name)
            self.kind_input.choose(anchor.kind)

    def add(self):
        self._save("")

    def rename(self):
        self._save(self.current().id)

    def _save(self, anchor_id):
        name, kind = self.name_input.text().strip(), self.kind_input.currentData()
        if not name:
            dialogs.warn(self, "Thiếu tên", "Hãy đặt tên cho điểm tựa.")
        elif any(a.id != anchor_id and (a.name, a.kind) == (name, kind) for a in self.vault.anchors()):
            dialogs.warn(self, "Đã có rồi", f"Đã có điểm tựa tên “{name}”.")
        elif dialogs.attempt(self, "Chưa lưu điểm tựa",
                             lambda: self.vault.save_anchor(Anchor(anchor_id, name, kind))):
            self.name_input.clear()
            self.load()

    def delete(self):
        anchor = self.current()
        if dialogs.ask(self, "Xóa điểm tựa", f"Xóa hẳn “{anchor.name}”? Không thể hoàn tác."
                       + deletion_warning(self.vault, [anchor.id]), "Xóa hẳn") and \
                dialogs.attempt(self, "Chưa xóa được", lambda: self.vault.delete_anchor(anchor.id)):
            self.name_input.clear()
            self.load()
