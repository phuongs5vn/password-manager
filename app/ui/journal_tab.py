"""Phần Nhật ký của tài khoản: ngày lập, các mục nhật ký và ảnh."""
from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QAbstractSpinBox, QCheckBox, QDateEdit, QFileDialog, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QVBoxLayout, QWidget)

from app.ui import dialogs, photos
from app.ui.widgets import Dialog, button, label
from app.vault import Entry

DATE_FORMAT = "dd/MM/yyyy"
PREVIEW = 300, 170


def _date_input(value=""):
    field = QDateEdit()
    field.setDisplayFormat(DATE_FORMAT)
    field.setButtonSymbols(QAbstractSpinBox.NoButtons)  # gõ số hoặc dùng phím lên xuống
    field.setDateRange(QDate(1900, 1, 1), QDate(2200, 12, 31))
    field.setDate(QDate.fromString(value or date.today().isoformat(), Qt.ISODate))
    return field


def _iso(field):
    return field.date().toString(Qt.ISODate)


def shown_date(value):
    return QDate.fromString(value, Qt.ISODate).toString(DATE_FORMAT)


class PhotoView(Dialog):
    """Ảnh lớn. Chỉ nằm trong bộ nhớ và mất khi đóng."""

    def __init__(self, image, parent=None):
        super().__init__("Ảnh", parent)
        area = self.screen().availableSize() * 0.8
        picture = QLabel()
        picture.setAlignment(Qt.AlignCenter)
        picture.setPixmap(_fitted(image, area.width(), area.height()))
        self.btn_close = button("Đóng", self.accept, "primary")
        self.body.addWidget(picture, 1)
        self.body.addWidget(self.btn_close)


def _fitted(image, width, height):
    if image.width() <= width and image.height() <= height:
        return QPixmap.fromImage(image)
    return QPixmap.fromImage(image.scaled(int(width), int(height), Qt.KeepAspectRatio, Qt.SmoothTransformation))


class EntryDialog(Dialog):
    def __init__(self, vault, entry, parent=None):
        super().__init__("Sửa mục nhật ký" if entry.id else "Thêm mục nhật ký", parent)
        self.vault = vault
        self.entry = entry
        self.photo = None      # ảnh mới chọn
        self.has_photo = False
        self.image = None
        self.date_input = _date_input(entry.date)
        self.text_input = QPlainTextEdit(entry.text)
        self.text_input.setTabChangesFocus(True)
        self.text_input.setPlaceholderText("Chuyện gì đáng nhớ với tài khoản này?")
        self.text_input.setFixedHeight(120)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.btn_photo = button("Chọn ảnh", self.choose_photo)
        self.btn_view = button("Xem lớn", self.view_photo)
        self.btn_remove = button("Bỏ ảnh", self.remove_photo)
        self.btn_save = button("Lưu", self.save, "primary")
        row = QHBoxLayout()
        for widget in (self.btn_photo, self.btn_view, self.btn_remove):
            row.addWidget(widget)
        row.addStretch()
        for widget in (label("Ngày", "muted"), self.date_input, label("Nội dung", "muted"), self.text_input,
                       self.preview):
            self.body.addWidget(widget)
        self.body.addLayout(row)
        self.body.addWidget(label("Ảnh được thu nhỏ, bỏ vị trí GPS rồi mã hóa trong kho. File ảnh gốc của bạn "
                                  "vẫn nằm ở chỗ cũ.", "muted", wrap=True))
        self.body.addWidget(self.btn_save)
        if entry.image:
            dialogs.attempt(self, "Không xem được ảnh", lambda: self._show(photos.load(vault.image(entry.image))))
            self.has_photo = True
        self._update()
        self.text_input.setFocus()

    def _show(self, image):
        self.image = image
        self.preview.setPixmap(_fitted(image, *PREVIEW))

    def _update(self):
        self.preview.setVisible(self.image is not None)
        self.btn_view.setVisible(self.image is not None)
        self.btn_remove.setVisible(self.has_photo)
        self.btn_photo.setText("Đổi ảnh" if self.has_photo else "Chọn ảnh")
        self.adjustSize()

    def choose_photo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh", "", photos.FILTER)
        if not path:
            return
        try:
            self.photo = photos.prepare(path)
        except photos.PhotoError as error:
            dialogs.warn(self, "Chưa thêm được ảnh", str(error))
            return
        self._show(photos.load(self.photo))
        self.has_photo = True
        self._update()

    def remove_photo(self):
        self.photo, self.image, self.has_photo = None, None, False
        self.preview.clear()
        self._update()

    def view_photo(self):
        dialogs.run(PhotoView(self.image, self))

    def save(self):
        text = self.text_input.toPlainText().strip()
        if not text and not self.has_photo:
            dialogs.warn(self, "Mục này đang trống", "Hãy viết vài chữ hoặc chọn một ảnh.")
            return
        entry = Entry(self.entry.id, self.entry.account_id, _iso(self.date_input), text,
                      self.entry.image if self.has_photo else "")
        if dialogs.attempt(self, "Chưa lưu được mục này", lambda: self.vault.save_entry(entry, self.photo)):
            self.accept()


class JournalTab(QWidget):
    def __init__(self, vault, account):
        super().__init__()
        self.vault = vault
        self.account_id = account.id
        self.knows_date = QCheckBox("Nhớ ngày lập tài khoản")
        self.knows_date.setChecked(bool(account.founded_on))
        self.founded_input = _date_input(account.founded_on)
        keep_size = self.founded_input.sizePolicy()
        keep_size.setRetainSizeWhenHidden(True)
        self.founded_input.setSizePolicy(keep_size)
        self.founded_input.setVisible(bool(account.founded_on))
        self.knows_date.toggled.connect(self.founded_input.setVisible)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.itemActivated.connect(lambda item: self.edit())
        self.list.currentItemChanged.connect(lambda *items: self._update_buttons())
        self.hint = label("", "muted", wrap=True)
        self.btn_add = button("Thêm mục", self.add)
        self.btn_edit = button("Mở", self.edit)
        self.btn_delete = button("Xóa", self.delete, "danger")
        founded = QHBoxLayout()
        founded.addWidget(self.knows_date)
        founded.addWidget(self.founded_input, 1)
        buttons = QHBoxLayout()
        buttons.addWidget(self.btn_add)
        buttons.addWidget(self.btn_edit)
        buttons.addStretch()
        buttons.addWidget(self.btn_delete)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(10)
        layout.addLayout(founded)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.hint)
        layout.addLayout(buttons)
        self.load()

    def founded_on(self):
        return _iso(self.founded_input) if self.knows_date.isChecked() else ""

    def load(self):
        entries = self.vault.journal(self.account_id) if self.account_id else []
        self.list.clear()
        for entry in entries:
            first = entry.text.split("\n")[0]
            item = QListWidgetItem(f"{shown_date(entry.date)}{'  ·  có ảnh' if entry.image else ''}\n{first}".strip())
            item.setData(Qt.UserRole, entry)
            self.list.addItem(item)
        self.list.setCurrentRow(0)
        self.list.setVisible(bool(entries))
        self.hint.setText("Mục nhật ký được lưu ngay, không cần bấm Lưu tài khoản." if self.account_id else
                          "Hãy lưu tài khoản trước, rồi mở lại để viết nhật ký.")
        self.btn_add.setEnabled(bool(self.account_id))
        self._update_buttons()

    def _update_buttons(self):
        for widget in (self.btn_edit, self.btn_delete):
            widget.setEnabled(self.current() is not None)

    def current(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def add(self):
        self._open(Entry(account_id=self.account_id))

    def edit(self):
        self._open(self.current())

    def _open(self, entry):
        if dialogs.run(EntryDialog(self.vault, entry, self)):
            self.load()

    def delete(self):
        entry = self.current()
        if dialogs.ask(self, "Xóa mục nhật ký", f"Xóa hẳn mục ngày {shown_date(entry.date)}"
                       f"{' cùng ảnh của nó' if entry.image else ''}? Không thể hoàn tác.", "Xóa hẳn") and \
                dialogs.attempt(self, "Chưa xóa được", lambda: self.vault.delete_entry(entry.id)):
            self.load()
