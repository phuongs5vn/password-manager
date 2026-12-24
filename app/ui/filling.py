"""Quyết định điền tài khoản nào vào cửa sổ đích, hỏi lại khi chưa chắc."""
import time
from dataclasses import replace

from PySide6.QtCore import QObject

from app import matching, sequence
from app.typist import NEEDS_PASSWORD, Fill
from app.ui import dialogs
from app.ui.chooser import Chooser

PASSWORD_LEFT_SECONDS = 60


class Filler(QObject):
    def __init__(self, session, autofill, say, reload):
        """reload() vẽ lại bảng tài khoản sau khi lưu thêm địa chỉ hoặc chương trình."""
        super().__init__()
        self.vault = session.vault
        self.session = session
        self.autofill = autofill
        self.say = say
        self.reload = reload
        self._chosen = None   # id tài khoản khi bấm nút trong app
        self._current = None  # (cửa sổ, id) đang điền
        self._left = None     # (cửa sổ, id, lúc đó) còn thiếu mật khẩu
        autofill.ready.connect(self._on_ready)
        autofill.finished.connect(self._on_finished)

    def close(self):
        """Gọi khi khóa app."""
        self.autofill.ready.disconnect(self._on_ready)
        self.autofill.finished.disconnect(self._on_finished)

    def from_button(self, account_id):
        self._chosen = account_id
        self.say("Hãy đặt con trỏ vào ô đăng nhập của trang cần điền.")
        self.autofill.start(self.vault.setting("autofill_delay"))

    def from_hotkey(self):
        if self.autofill.active:
            self.autofill.cancel()
        else:
            self._chosen = None
            self.autofill.start()

    # ------------------------------------------------------------ chọn tài khoản

    def _on_ready(self, target):
        account, only_password, asked = self._pick(target)
        if account is not None:
            approved, asked_again = self._approve(account, target)
            asked = asked or asked_again
            if approved is not None and self.autofill.choosing:
                script = sequence.ONLY_PASSWORD if only_password else account.fill_sequence
                self._current = (target.window.handle, account.id)
                self.autofill.type(Fill(account.username, account.password, script,
                                        tuple(matching.account_urls(account)), approved),
                                   self.vault.setting("human_typing"), bring_front=asked)
                return
        self.autofill.cancel()

    def _pick(self, target):
        """(tài khoản, chỉ điền mật khẩu, đã mở bảng chọn). Tài khoản None nghĩa là thôi không điền."""
        accounts = self.vault.accounts()
        by_id = {account.id: account for account in accounts}
        left, self._left = self._left, None
        if self._chosen is not None:
            return by_id.get(self._chosen), False, False
        if left and left[0] == target.window.handle and time.monotonic() - left[2] <= PASSWORD_LEFT_SECONDS:
            if left[1] in by_id:
                return by_id[left[1]], True, False
        found = matching.find(accounts, target.window.title, target.program, target.url)
        if found.kind is matching.Kind.SURE:
            return found.accounts[0], False, False
        chooser = Chooser(accounts, found.accounts, target)
        if not dialogs.run(chooser) or not self.session.is_open:
            return None, False, True
        account = chooser.selected()
        if chooser.remember.isChecked():
            account = self._keep(replace(account, programs=(*account.programs, target.program))) or account
        return account, False, True

    def _approve(self, account, target):
        """(địa chỉ được phép dù không khớp, đã hỏi). Địa chỉ None nghĩa là không điền."""
        url = target.url
        if not url or matching.account_matches(account, url):
            return "", False
        page = matching.site_name(url)
        saved = [matching.site_name(u) or u for u in matching.account_urls(account)]
        if saved:
            agreed = dialogs.ask(None, "Địa chỉ không khớp",
                                 f"Tài khoản “{account.title}” được lưu cho:\n{', '.join(saved)}\n\n"
                                 f"Trang đang mở là:\n{page}\n\n"
                                 "Trang giả mạo hay dùng tên gần giống. Chỉ điền nếu bạn chắc đây là trang thật.",
                                 "Vẫn điền")
            return (url if agreed else None), True
        choice = dialogs.choose(None, "Tài khoản chưa có địa chỉ",
                                f"Tài khoản “{account.title}” chưa lưu địa chỉ web, nên app chưa so được "
                                f"với trang đang mở:\n{page}",
                                ["Điền và lưu địa chỉ này", "Chỉ điền lần này"])
        if choice == 0 and self.session.is_open:
            self._keep(replace(account, url=matching.origin(url)))
        return (None if choice is None else url), True

    def _keep(self, account):
        """Lưu điều vừa ghi nhớ. Không lưu được thì báo, nhưng vẫn điền tiếp lần này."""
        if dialogs.attempt(None, "Chưa ghi nhớ được", lambda: self.vault.save(account)):
            self.reload()
            return account
        return None

    def _on_finished(self, outcome):
        if outcome in NEEDS_PASSWORD and self._current:
            self._left = (*self._current, time.monotonic())
        self._current = None
