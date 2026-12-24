"""Gõ username và mật khẩu theo kịch bản, kiểm tra an toàn trước từng phím."""
import random
import threading
import time
from dataclasses import dataclass, field
from enum import Enum

from app import matching, sequence, windows
from app.uia import Field


class Outcome(Enum):
    DONE = "Đã điền xong."
    LOCKED = "Đã dừng tự điền vì app đã khóa."
    CANCELLED = "Đã hủy tự điền."
    WINDOW_CHANGED = "Đã dừng tự điền vì cửa sổ đích không còn ở trước."
    TITLE_CHANGED = ("Đã dừng tự điền vì tiêu đề cửa sổ đã đổi, có thể do chuyển tab. "
                     "Mật khẩu chưa được gõ hoặc mới gõ một phần.")
    PAGE_CHANGED = "Đã dừng tự điền vì trang đang mở không khớp địa chỉ của tài khoản."
    PAGE_UNKNOWN = "Đã dừng và chưa gõ mật khẩu vì không đọc lại được địa chỉ trang."
    BROWSER_UI = ("Đã dừng tự điền vì con trỏ đang ở thanh địa chỉ hoặc ô tìm kiếm của trình duyệt. "
                  "Hãy bấm vào ô đăng nhập rồi thử lại.")
    NO_FIELD = "Chưa điền gì vì con trỏ chưa nằm trong ô nhập nào. Hãy bấm vào ô đăng nhập rồi thử lại."
    NOT_PASSWORD = "Đã dừng và chưa gõ mật khẩu vì ô đang chọn không phải ô mật khẩu."
    FIELD_CHANGED = "Đã dừng tự điền vì con trỏ đã sang chỗ khác. Ô đang điền có thể mới có một phần."
    NO_PASSWORD_FIELD = ("Đã điền username nhưng không thấy ô mật khẩu. "
                         "Đặt con trỏ vào ô mật khẩu rồi bấm phím tắt lần nữa.")
    PASSWORD_LEFT = "Đặt con trỏ vào ô mật khẩu rồi bấm phím tắt lần nữa."
    MODIFIERS_HELD = "Đã dừng tự điền vì phím Ctrl, Shift, Alt, Windows hoặc Enter bị giữ quá 2 giây."
    OWN_WINDOW = "Chưa điền gì vì cửa sổ đang mở là chính app này."
    NO_WINDOW = "Chưa điền gì vì không có cửa sổ nào đang mở."
    UNTYPABLE = "Chưa điền gì vì username hoặc mật khẩu có ký tự xuống dòng hay ký tự điều khiển."
    BAD_SEQUENCE = "Chưa điền gì vì kịch bản tự điền của tài khoản này không hợp lệ. Hãy sửa trong tài khoản."
    ERROR = "Đã dừng tự điền vì Windows báo lỗi khi gõ phím."


# Username đã vào chỗ, lần bấm phím tắt sau chỉ cần điền mật khẩu
NEEDS_PASSWORD = (Outcome.NO_PASSWORD_FIELD, Outcome.PASSWORD_LEFT)


@dataclass(frozen=True)
class Target:
    """Cửa sổ sẽ được gõ vào, đúng như lúc người dùng bấm tự điền."""

    window: windows.Window
    program: str = ""
    field: Field | None = None

    @property
    def url(self):
        """Địa chỉ trang web, trống nếu không phải trang web hoặc không đọc được."""
        return web_url(self.field)


@dataclass(frozen=True)
class Fill:
    username: str = field(repr=False)
    password: str = field(repr=False)
    sequence: str = ""
    urls: tuple = ()
    approved: str = ""  # địa chỉ không khớp nhưng người dùng đã đồng ý điền

    def allows(self, url):
        return matching.same_site(self.approved, url) or any(matching.url_matches(u, url) for u in self.urls)


def web_url(seen):
    return seen.url if seen is not None and seen.in_page and matching.is_web(seen.url) else ""


class _Stop(Exception):
    def __init__(self, outcome):
        self.outcome = outcome


RETRY = 0.2


def settle(ask, program, sleep):
    """Hỏi đến khi biết ô nào đang được chọn. Trình duyệt chỉ bật trợ năng sau lần hỏi đầu."""
    for attempt in range(8 if program in matching.BROWSERS else 2):
        if attempt:
            sleep(RETRY)
        seen = ask()
        if seen is not None and seen.known:
            return seen
    return None


class Typist:
    """Mọi thứ chạm vào máy thật được truyền từ ngoài vào để test bằng đồ giả.

    Không có reader, hoặc reader không trả lời, thì gõ đúng theo kịch bản như khi chưa có UI Automation.
    """

    MODIFIER_TIMEOUT = 2.0
    POLL = 0.05
    MAX_TABS = 4
    PASSWORD_TIMEOUT = 10

    def __init__(self, *, is_unlocked, reader=None, write_char=windows.write_char,
                 press_key=windows.press_key, foreground=windows.foreground_window, sleep=time.sleep,
                 modifiers_down=windows.modifiers_down, activate=windows.bring_to_front):
        self._is_unlocked = is_unlocked
        self._reader = reader
        self._write_char = write_char
        self._press_key = press_key
        self._foreground = foreground
        self._sleep = sleep
        self._modifiers_down = modifiers_down
        self._activate = activate
        # Kiểm tra và gõ nằm chung một khóa: cancel() trả về rồi thì không còn phím nào được gõ.
        self._gate = threading.Lock()
        self._cancelled = False

    def cancel(self):
        with self._gate:
            self._cancelled = True

    def run(self, fill, target, human=False, bring_front=False):
        """bring_front: vừa đóng bảng chọn của app nên phải đưa cửa sổ đích ra trước đã."""
        if any(ord(char) < 32 or ord(char) == 127 for char in fill.username + fill.password):
            return Outcome.UNTYPABLE
        try:
            steps = sequence.parse(fill.sequence)
        except ValueError:
            return Outcome.BAD_SEQUENCE
        self._fill, self._target, self._human = fill, target, human
        self._title = target.window.title  # None: tiêu đề được phép đổi, ví dụ sau khi bấm Enter
        self._page_seen = bool(target.url)
        self._secret_seen = False          # đã thấy đúng ô mật khẩu
        self._secret_typed = False
        try:
            if bring_front:
                self._return_to_target()
            self._wait_for_modifiers()
            self._follow(steps)
            return Outcome.DONE
        except _Stop as stop:
            return stop.outcome
        except Exception:  # không đưa nội dung lỗi ra ngoài, phòng khi có mật khẩu trong đó
            return Outcome.ERROR

    # ------------------------------------------------------------- kịch bản

    def _follow(self, steps):
        seen = self._settle()
        preset = steps in (sequence.parse(sequence.ONE_PAGE), sequence.parse(sequence.TWO_PAGES))
        if preset and seen is not None:
            if seen.is_password:
                return self._type_password(replace=True)
            if not seen.is_input:
                raise _Stop(Outcome.NO_FIELD)
            if steps == sequence.parse(sequence.ONE_PAGE):
                self._type_username(replace=True)
                self._go_to_password()
                return self._type_password(replace=True)
        for name, seconds in steps:
            if name == "USERNAME":
                self._type_username(replace=preset)
            elif name == "PASSWORD":
                self._type_password(replace=preset)
            elif name == "TAB":
                self._press_tab()
            elif name == "ENTER":
                self._press("enter")
                self._title = None
            elif name == "WAIT":
                self._wait(seconds)
            elif name == "WAIT_PASSWORD":
                self._wait_for_password(answered=seen is not None)

    def _type_username(self, replace):
        self._wait_for_modifiers()
        seen = self._settle()
        if seen is not None and seen.in_page and not (seen.is_input or seen.is_password):
            raise _Stop(Outcome.NO_FIELD)  # gõ vào thân trang có thể kích hoạt phím tắt của trang
        if replace and seen is not None and seen.is_input:
            self._press("ctrl+a")  # thay chữ trình duyệt đã điền sẵn
        in_password = seen is not None and seen.is_password
        for char in self._fill.username:
            self._send(self._write_char, char, avoid_password=not in_password)
            self._pause()

    def _type_password(self, replace):
        self._wait_for_modifiers()
        seen = self._settle()
        if self._title is None:
            if self._page_seen and not web_url(seen):
                raise _Stop(Outcome.PAGE_UNKNOWN)
            self._title = self._check().title
        self._secret_seen = seen is not None and seen.is_password
        if replace and self._secret_seen:
            self._press("ctrl+a", secret=True)
        for char in self._fill.password:
            self._send(self._write_char, char, secret=True)
            self._secret_typed = True
            self._pause()

    def _go_to_password(self):
        """Bấm Tab đến ô mật khẩu, không gặp thì tìm trong trang."""
        for _ in range(self.MAX_TABS):
            self._press_tab()
            seen = self._ask()
            if seen is not None and seen.is_password:
                return
            if matching.is_browser_ui(seen, self._target.program):
                break  # đã Tab ra khỏi trang
        self._check()
        if self._reader.focus_only_password():
            self._sleep(0.1)
            seen = self._ask()
            if seen is not None and seen.is_password:
                return
        raise _Stop(Outcome.NO_PASSWORD_FIELD)

    def _press_tab(self):
        before = self._ask()
        self._press("tab")
        self._sleep(0.1)
        for _ in range(6):  # trình duyệt chuyển ô chậm hơn một chút so với phím
            seen = self._ask()
            if before is None or seen is None or seen.key != before.key:
                return
            self._sleep(self.POLL)

    def _wait_for_password(self, answered):
        """Không đọc được ô đang chọn thì dừng. Không đoán giờ rồi gõ mật khẩu mù."""
        for _ in range(round(self.PASSWORD_TIMEOUT / RETRY)) if answered else ():
            self._sleep(RETRY)
            seen = self._ask()
            if seen is not None and seen.is_password:
                return
        raise _Stop(Outcome.PASSWORD_LEFT)

    def _wait(self, seconds):
        for _ in range(round(seconds / self.POLL)):
            self._check()
            self._sleep(self.POLL)

    # ------------------------------------------------------------- kiểm tra

    def _check(self):
        if not self._is_unlocked():
            raise _Stop(Outcome.LOCKED)
        if self._cancelled:
            raise _Stop(Outcome.CANCELLED)
        window = self._foreground()
        if window is None or window.handle != self._target.window.handle:
            raise _Stop(Outcome.WINDOW_CHANGED)
        return window

    def _ask(self):
        """Ô đang được chọn trong cửa sổ đích, None nếu không trả lời."""
        seen = self._reader.focused() if self._reader is not None else None
        self._check()  # sau khi hỏi, để chắc câu trả lời là về cửa sổ đích
        return seen

    def _judge(self, seen):
        """Dừng nếu đang ở chỗ không được gõ. Trả về None khi không biết ô nào đang được chọn."""
        if matching.is_browser_ui(seen, self._target.program):
            raise _Stop(Outcome.BROWSER_UI)
        if seen is None or not seen.known:
            return None
        url = web_url(seen)
        if url:
            if not self._fill.allows(url):
                raise _Stop(Outcome.PAGE_CHANGED)
            self._page_seen = True
        return seen

    def _settle(self):
        if self._reader is None:
            self._check()
            return None
        return self._judge(settle(self._ask, self._target.program, self._sleep))

    def _send(self, action, value, secret=False, avoid_password=False):
        for _ in range(5):
            title = self._check().title
            seen = self._judge(self._ask())
            if avoid_password and seen is not None and seen.is_password:
                raise _Stop(Outcome.FIELD_CHANGED)
            if secret:
                if seen is None and self._secret_seen:
                    seen = self._settle()
                if (self._secret_seen if seen is None else not seen.is_password):
                    raise _Stop(Outcome.FIELD_CHANGED if self._secret_typed else Outcome.NOT_PASSWORD)
            with self._gate:
                if self._check().title != title:
                    continue  # trang vừa đổi trong lúc hỏi, câu trả lời có thể là của trang trước
                # Nhiều trang tự đổi tiêu đề, nên đọc lại được địa chỉ và vẫn khớp thì gõ tiếp
                if secret and title != self._title and not web_url(seen):
                    raise _Stop(Outcome.TITLE_CHANGED)
                action(value)
                return
        raise _Stop(Outcome.TITLE_CHANGED)

    def _press(self, key, secret=False):
        self._wait_for_modifiers()  # đang giữ Ctrl mà bấm Tab thì thành chuyển tab
        self._send(self._press_key, key, secret)

    def _wait_for_modifiers(self, check=None):
        for _ in range(round(self.MODIFIER_TIMEOUT / self.POLL)):
            (check or self._check)()
            if not self._modifiers_down():
                return
            self._sleep(self.POLL)
        raise _Stop(Outcome.MODIFIERS_HELD)

    def _return_to_target(self):
        def still_wanted():
            if not self._is_unlocked():
                raise _Stop(Outcome.LOCKED)
            if self._cancelled:
                raise _Stop(Outcome.CANCELLED)

        # Còn giữ Enter mà trả con trỏ về trang thì Enter lặp lại sẽ gửi biểu mẫu đi
        self._wait_for_modifiers(still_wanted)
        self._activate(self._target.window.handle)
        for _ in range(20):
            still_wanted()
            self._sleep(self.POLL)
            window = self._foreground()
            if window is not None and window.handle == self._target.window.handle:
                self._sleep(0.1)  # để cửa sổ trả con trỏ về đúng ô cũ
                return
        raise _Stop(Outcome.WINDOW_CHANGED)

    def _pause(self):
        # random là đủ ở đây: độ trễ khi gõ không liên quan tới bảo mật
        self._sleep(random.uniform(0.02, 0.1) if self._human else 0.01)
