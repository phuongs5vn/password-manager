from dataclasses import replace

from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget)

from app import sequence
from app.ui import dialogs
from app.ui.generator_dialog import PasswordGeneratorDialog
from app.ui.journal_tab import JournalTab
from app.ui.links_form import LinksForm
from app.ui.secret_edit import SecretLineEdit
from app.ui.widgets import Dialog, Dropdown, button, label, scroll, tab_widget
from app.vault import Account

# Kho lưu tên gốc bên trái, giao diện hiện tên bên phải
CATEGORIES = {"Social": "Mạng xã hội", "Email": "Email", "Game": "Game",
              "Bank": "Ngân hàng", "Work": "Công việc", "Study": "Học tập"}


def category_label(category):
    return CATEGORIES.get(category, category)


class AccountDialog(Dialog):
    def __init__(self, vault, copy_secret, account=None, parent=None):
        super().__init__("Sửa tài khoản" if account else "Thêm tài khoản", parent)
        self.vault = vault
        self.copy_secret = copy_secret
        self.original = account or Account(category="Social")
        self.tabs = tab_widget()
        self.links_form = LinksForm(vault, self.original)
        self.links_tab, self.fill_tab = scroll(self.links_form), self._autofill_tab()
        self.journal_form = JournalTab(vault, self.original)
        for title, tab in (("Thông tin", self._info_tab()), ("Đường vào", self.links_tab),
                           ("Tự điền", self.fill_tab), ("Nhật ký", self.journal_form)):
            self.tabs.addTab(tab, title)
        self.btn_save = button("Lưu tài khoản", self.save_data, "primary")
        self.btn_save.setDefault(True)
        self.body.addWidget(self.tabs)
        self.body.addWidget(self.btn_save)
        self.title_input.setFocus()

    def _info_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(6)
        self.title_input = QLineEdit(self.original.title)
        self.title_input.setPlaceholderText("Tên trang web hoặc ứng dụng")
        self.url_input = QLineEdit(self.original.url)
        self.url_input.setPlaceholderText("Ví dụ: https://facebook.com")
        self.username_input = QLineEdit(self.original.username)
        self.username_input.setPlaceholderText("Tên đăng nhập hoặc email")
        self.password_input = SecretLineEdit(self.copy_secret, self.original.password)
        self.password_input.setEchoMode(QLineEdit.Password)
        self.btn_gen = button("Sinh", self.open_generator)
        pass_layout = QHBoxLayout()
        pass_layout.addWidget(self.password_input)
        pass_layout.addWidget(self.btn_gen)

        self.category_input = Dropdown((text, value) for value, text in CATEGORIES.items())
        if self.original.category not in CATEGORIES:
            # Danh mục lạ (ví dụ nhập từ file) phải giữ nguyên, không đổi ngầm sang mục đầu
            self.category_input.addItem(self.original.category or "(Chưa chọn)", self.original.category)
        self.category_input.choose(self.original.category)

        self.note_input = QLineEdit(self.original.note)
        self.note_input.setPlaceholderText("Ghi chú")
        self.fav_checkbox = QCheckBox("Đánh dấu yêu thích")
        self.fav_checkbox.setChecked(self.original.is_favorite)

        for text, field in (("Tên", self.title_input), ("Địa chỉ web", self.url_input),
                             ("Username", self.username_input), ("Mật khẩu", pass_layout),
                             ("Danh mục", self.category_input), ("Ghi chú", self.note_input)):
            layout.addWidget(label(text, "muted"))
            (layout.addLayout if field is pass_layout else layout.addWidget)(field)
        layout.addWidget(self.fav_checkbox)
        layout.addStretch()
        return tab

    def _autofill_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(6)
        saved = self.original.fill_sequence.strip() or sequence.ONE_PAGE
        presets = [value for _, value in sequence.PRESETS]
        self.sequence_input = Dropdown([*sequence.PRESETS, ("Tùy chỉnh", None)])
        self.sequence_input.setCurrentIndex(presets.index(saved) if saved in presets else len(presets))
        self.sequence_input.currentIndexChanged.connect(self._show_custom)
        self.custom_input = QLineEdit(saved)
        self.custom_hint = label("Các lệnh: {USERNAME}, {PASSWORD}, {TAB}, {ENTER}, {WAIT 2} để chờ từ 0.5 đến "
                                 "10 giây, và {WAIT_PASSWORD} để chờ đến khi ô mật khẩu hiện ra.", "muted", wrap=True)
        self.extra_urls_input = QPlainTextEdit("\n".join(self.original.extra_urls))
        self.extra_urls_input.setTabChangesFocus(True)
        self.extra_urls_input.setPlaceholderText("Mỗi dòng một địa chỉ, ví dụ: https://accounts.google.com")
        self.extra_urls_input.setFixedHeight(96)
        self.programs = self.original.programs
        self.programs_label = label("", "soft", wrap=True)
        self.btn_forget = button("Quên các phần mềm này", self._forget_programs)

        layout.addWidget(label("Cách điền", "muted"))
        layout.addWidget(self.sequence_input)
        layout.addWidget(self.custom_input)
        layout.addWidget(self.custom_hint)
        layout.addWidget(label("Trang khác cũng dùng tài khoản này", "muted"))
        layout.addWidget(self.extra_urls_input)
        layout.addWidget(self.programs_label)
        layout.addWidget(self.btn_forget)
        layout.addStretch()
        self._show_custom()
        self._show_programs()
        return tab

    def _show_custom(self):
        custom = self.sequence_input.currentData() is None
        self.custom_input.setVisible(custom)
        self.custom_hint.setVisible(custom)

    def _show_programs(self):
        self.programs_label.setText("Phần mềm đã ghi nhớ: " + ", ".join(self.programs))
        self.programs_label.setVisible(bool(self.programs))
        self.btn_forget.setVisible(bool(self.programs))

    def _forget_programs(self):
        self.programs = ()
        self._show_programs()

    def _sequence(self):
        """Kiểu mặc định lưu trống, để tài khoản cũ và mới giống nhau."""
        chosen = self.sequence_input.currentData()
        text = self.custom_input.text().strip() if chosen is None else chosen
        return "" if text == sequence.ONE_PAGE else text

    def open_generator(self):
        dialog = PasswordGeneratorDialog(self.copy_secret, self)
        if dialogs.run(dialog):
            self.password_input.setText(dialog.result_display.text())
            self.password_input.setEchoMode(QLineEdit.Normal)

    def account(self):
        return replace(self.original, title=self.title_input.text(), url=self.url_input.text(),
                       username=self.username_input.text(), password=self.password_input.text(),
                       category=self.category_input.currentData(), note=self._note(),
                       is_favorite=self.fav_checkbox.isChecked(), fill_sequence=self._sequence(),
                       extra_urls=tuple(line.strip() for line in self.extra_urls_input.toPlainText().splitlines()
                                        if line.strip()),
                       programs=self.programs, founded_on=self.journal_form.founded_on(),
                       **self.links_form.values())

    def _note(self):
        # Ô một dòng biến xuống dòng thành dấu cách; chưa sửa thì trả lại đúng ghi chú gốc
        shown = QLineEdit(self.original.note).text()
        return self.original.note if self.note_input.text() == shown else self.note_input.text()

    def save_data(self):
        if not self.title_input.text().strip():
            dialogs.warn(self, "Thiếu thông tin", "Cần có tên.")
            return
        if not self.password_input.text() and self.links_form.has_password.isChecked():
            dialogs.warn(self, "Thiếu thông tin", "Cần có mật khẩu. Nếu tài khoản này không đăng nhập bằng mật khẩu "
                                                  "thì hãy bỏ dấu ở phần Đường vào.")
            return
        try:
            sequence.parse(self._sequence())
        except ValueError as error:
            self.tabs.setCurrentWidget(self.fill_tab)
            dialogs.warn(self, "Kịch bản tự điền chưa đúng", str(error))
            return
        if dialogs.attempt(self, "Chưa lưu tài khoản", lambda: self.vault.save(self.account())):
            self.accept()
