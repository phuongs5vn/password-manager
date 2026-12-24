"""Tự điền, phím tắt toàn hệ thống và clipboard. Không phụ thuộc widget."""
import ctypes
import hashlib
import os
import random
import secrets
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass
from enum import Enum

import keyboard
import pyperclip
from PySide6.QtCore import (QAbstractNativeEventFilter, QCoreApplication, QObject, Qt,
                            QTimer, Signal)

# ---------------------------------------------------------------- Windows API

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]

MODIFIER_KEYS = (0x10, 0x11, 0x12, 0x5B, 0x5C)  # Shift, Ctrl, Alt, Windows trái và phải


@dataclass(frozen=True)
class Window:
    handle: int
    title: str
    pid: int


def foreground_window():
    """Cửa sổ đang ở trước, hoặc None nếu không có."""
    handle = user32.GetForegroundWindow()
    if not handle:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
    if pid.value == os.getpid():
        # Hỏi tiêu đề cửa sổ của chính mình từ luồng khác sẽ phải chờ luồng giao diện,
        # và luồng đó có thể đang chờ ta dừng gõ. Không cần tiêu đề thì đừng hỏi.
        return Window(handle, "", pid.value)
    buffer = ctypes.create_unicode_buffer(user32.GetWindowTextLengthW(handle) + 1)
    user32.GetWindowTextW(handle, buffer, len(buffer))
    return Window(handle, buffer.value, pid.value)


def modifiers_down():
    return any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in MODIFIER_KEYS)


def write_char(char):
    keyboard.write(char, exact=True, restore_state_after=False)


def press_key(name):
    keyboard.send(name)


# ------------------------------------------------------------------- Gõ phím

class Outcome(Enum):
    DONE = "Đã điền xong."
    LOCKED = "Đã dừng tự điền vì app đã khóa."
    CANCELLED = "Đã hủy tự điền."
    WINDOW_CHANGED = "Đã dừng tự điền vì cửa sổ đích không còn ở trước."
    TITLE_CHANGED = ("Đã dừng tự điền vì tiêu đề cửa sổ đã đổi, có thể do chuyển tab. "
                     "Mật khẩu chưa được gõ hoặc mới gõ một phần.")
    MODIFIERS_HELD = "Đã hủy tự điền vì phím Ctrl, Shift, Alt hoặc Windows bị giữ quá 2 giây."
    OWN_WINDOW = "Chưa điền gì vì cửa sổ đang mở là chính app này."
    NO_WINDOW = "Chưa điền gì vì không có cửa sổ nào đang mở."
    UNTYPABLE = "Chưa điền gì vì username hoặc mật khẩu có ký tự xuống dòng hay ký tự điều khiển."
    ERROR = "Đã dừng tự điền vì Windows báo lỗi khi gõ phím."


class _Stop(Exception):
    def __init__(self, outcome):
        self.outcome = outcome


class Typist:
    """Gõ username, Tab, mật khẩu và kiểm tra an toàn trước từng phím.

    Mọi thứ chạm vào máy thật được truyền từ ngoài vào để test bằng đồ giả.
    """

    MODIFIER_TIMEOUT = 2.0
    POLL = 0.05

    def __init__(self, *, is_unlocked, write_char=write_char, press_key=press_key,
                 foreground=foreground_window, sleep=time.sleep,
                 modifiers_down=modifiers_down):
        self._is_unlocked = is_unlocked
        self._write_char = write_char
        self._press_key = press_key
        self._foreground = foreground
        self._sleep = sleep
        self._modifiers_down = modifiers_down
        # Kiểm tra và gõ nằm chung một khóa: cancel() trả về rồi thì không còn phím nào được gõ.
        self._gate = threading.Lock()
        self._cancelled = False

    def cancel(self):
        with self._gate:
            self._cancelled = True

    def run(self, username, password, target, human=False):
        if any(ord(char) < 32 or ord(char) == 127 for char in username + password):
            return Outcome.UNTYPABLE
        try:
            self._wait_for_modifiers(target)
            for char in username:
                self._send(self._write_char, char, target)
                self._pause(human)
            self._wait_for_modifiers(target)
            self._send(self._press_key, "tab", target)
            self._sleep(0.1)
            for char in password:
                self._send(self._write_char, char, target, same_title=True)
                self._pause(human)
            return Outcome.DONE
        except _Stop as stop:
            return stop.outcome
        except Exception:  # không đưa nội dung lỗi ra ngoài, phòng khi có mật khẩu trong đó
            return Outcome.ERROR

    def _check(self, target, same_title=False):
        if not self._is_unlocked():
            raise _Stop(Outcome.LOCKED)
        if self._cancelled:
            raise _Stop(Outcome.CANCELLED)
        window = self._foreground()
        if window is None or window.handle != target.handle:
            raise _Stop(Outcome.WINDOW_CHANGED)
        if same_title and window.title != target.title:
            raise _Stop(Outcome.TITLE_CHANGED)

    def _send(self, action, value, target, same_title=False):
        with self._gate:
            self._check(target, same_title)
            action(value)

    def _wait_for_modifiers(self, target):
        for _ in range(round(self.MODIFIER_TIMEOUT / self.POLL)):
            self._check(target)
            if not self._modifiers_down():
                return
            self._sleep(self.POLL)
        raise _Stop(Outcome.MODIFIERS_HELD)

    def _pause(self, human):
        # random là đủ ở đây: độ trễ khi gõ không liên quan tới bảo mật
        self._sleep(random.uniform(0.02, 0.1) if human else 0.01)


class Autofill(QObject):
    """Đếm ngược trên luồng giao diện rồi gõ ở luồng riêng."""

    changed = Signal()
    finished = Signal(object)
    _typed = Signal(object)

    def __init__(self, is_unlocked, *, second_ms=1000, foreground=foreground_window,
                 parent=None, **typist_options):
        super().__init__(parent)
        self._is_unlocked = is_unlocked
        self._foreground = foreground
        self._typist_options = typist_options
        self._typist = None
        self._job = None
        self.remaining = 0
        self._timer = QTimer(self)
        self._timer.setInterval(second_ms)
        self._timer.timeout.connect(self._tick)
        self._typed.connect(self._finish, Qt.QueuedConnection)

    @property
    def counting(self):
        return self._timer.isActive()

    @property
    def active(self):
        return self.counting or self._typist is not None

    def start(self, credentials, delay, human=False):
        """credentials() trả về (username, password), chỉ được gọi khi đã đếm xong."""
        if self.active or not self._is_unlocked():
            return False
        self._job = (credentials, human)
        self.remaining = delay
        self._timer.start()
        self.changed.emit()
        return True

    def cancel(self):
        if self.counting:
            self._finish(Outcome.CANCELLED if self._is_unlocked() else Outcome.LOCKED)
        elif self._typist is not None:
            self._typist.cancel()

    def _tick(self):
        self.remaining -= 1
        if self.remaining > 0:
            self.changed.emit()
            return
        self._timer.stop()
        credentials, human = self._job
        self._job = None
        if not self._is_unlocked():
            return self._finish(Outcome.LOCKED)
        target = self._foreground()
        if target is None:
            return self._finish(Outcome.NO_WINDOW)
        if target.pid == os.getpid():
            return self._finish(Outcome.OWN_WINDOW)
        username, password = credentials()
        self._typist = Typist(is_unlocked=self._is_unlocked, foreground=self._foreground,
                              **self._typist_options)
        threading.Thread(target=self._type, args=(self._typist, username, password, target, human),
                         daemon=True).start()
        self.changed.emit()

    def _type(self, typist, username, password, target, human):
        outcome = typist.run(username, password, target, human)
        try:
            self._typed.emit(outcome)
        except RuntimeError:
            pass  # app đang thoát

    def _finish(self, outcome):
        self._timer.stop()
        self._job = None
        self._typist = None
        self.remaining = 0
        self.changed.emit()
        self.finished.emit(outcome)


# ------------------------------------------------------------------- Phím tắt

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000
WM_HOTKEY = 0x0312
DEFAULT_HOTKEY = "Ctrl+Shift+A"


def parse_hotkey(text):
    """Đổi 'Ctrl+Shift+A' thành (cờ phím phụ, mã phím). Sai thì báo ValueError."""
    *names, key = text.split("+")
    flags = {"Ctrl": MOD_CONTROL, "Shift": MOD_SHIFT, "Alt": MOD_ALT}
    mods = 0
    for name in names:
        if name not in flags:
            raise ValueError("Phím tắt chỉ dùng được Ctrl, Shift, Alt.")
        mods |= flags[name]
    if not mods & (MOD_CONTROL | MOD_ALT):
        raise ValueError("Phím tắt phải có Ctrl hoặc Alt.")
    if len(key) == 1 and key.isascii() and key.isalnum():
        return mods, ord(key.upper())
    if key[:1] == "F" and key[1:].isascii() and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        return mods, 0x70 + int(key[1:]) - 1
    raise ValueError("Phím tắt phải kết thúc bằng chữ cái, chữ số hoặc F1 đến F24.")


class WindowsHotkeys:
    """RegisterHotKey gắn với luồng gọi nó, nên chỉ dùng trên luồng giao diện."""

    @staticmethod
    def register(hotkey_id, mods, vk):
        return bool(user32.RegisterHotKey(None, hotkey_id, mods | MOD_NOREPEAT, vk))

    @staticmethod
    def unregister(hotkey_id):
        user32.UnregisterHotKey(None, hotkey_id)


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, hotkey_id, callback):
        super().__init__()
        self._id = hotkey_id
        self._callback = callback

    def nativeEventFilter(self, event_type, message):
        if event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == self._id:
                self._callback()
                return True, 0
        return False, 0


class GlobalHotkey(QObject):
    pressed = Signal()
    ID = 0x504D

    def __init__(self, api=WindowsHotkeys, parent=None):
        super().__init__(parent)
        self._api = api
        self._filter = _HotkeyFilter(self.ID, self.pressed.emit)
        self.registered = False

    def register(self, text):
        """Trả về False nếu app khác đã giữ phím này."""
        mods, vk = parse_hotkey(text)
        self.unregister()
        if not self._api.register(self.ID, mods, vk):
            return False
        QCoreApplication.instance().installNativeEventFilter(self._filter)
        self.registered = True
        return True

    def unregister(self):
        if self.registered:
            self._api.unregister(self.ID)
            QCoreApplication.instance().removeNativeEventFilter(self._filter)
            self.registered = False


# ------------------------------------------------------------------ Clipboard

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = wintypes.LPVOID
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
user32.CreateWindowExW.restype = wintypes.HWND
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wintypes.UINT
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE

HWND_MESSAGE = wintypes.HWND(-3)
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x2
# Ba dấu hiệu Windows dùng để không đưa nội dung vào lịch sử (Win+V) và không đồng bộ lên đám mây.
# Dấu đầu chỉ cần có mặt. Hai dấu sau là số 0 kiểu DWORD, nghĩa là "không".
PRIVATE_FORMATS = ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory",
                   "CanUploadToCloudClipboard")


def _put_on_clipboard(clipboard_format, data):
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data)) if clipboard_format else None
    if not handle:
        raise OSError("Không chuẩn bị được dữ liệu cho clipboard.")
    ctypes.memmove(kernel32.GlobalLock(handle), data, len(data))
    kernel32.GlobalUnlock(handle)
    if not user32.SetClipboardData(clipboard_format, handle):  # thành công thì Windows giữ handle
        kernel32.GlobalFree(handle)
        raise OSError("Không ghi được vào clipboard.")


def copy_private(text):
    """Chép chữ mà không để lại trong lịch sử clipboard. Không gắn được dấu hiệu thì không chép."""
    # Clipboard cần một cửa sổ làm chủ thì mới cho ghi
    window = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
    if not window:
        raise OSError("Không mở được clipboard.")
    try:
        for _ in range(10):
            if user32.OpenClipboard(window):
                break
            time.sleep(0.02)
        else:
            raise OSError("App khác đang giữ clipboard.")
        try:
            user32.EmptyClipboard()
            for name in PRIVATE_FORMATS:
                _put_on_clipboard(user32.RegisterClipboardFormatW(name), bytes(4))
            _put_on_clipboard(CF_UNICODETEXT, text.encode("utf-16-le", "surrogatepass") + b"\0\0")
        except OSError:
            user32.EmptyClipboard()
            raise
        finally:
            user32.CloseClipboard()
    finally:
        user32.DestroyWindow(window)


class SecretClipboard(QObject):
    """Chép mật khẩu rồi tự xóa, nhưng chỉ khi clipboard vẫn là mật khẩu đó."""

    TIMEOUT_MS = 20_000
    RETRY_MS = 500

    def __init__(self, copy=None, paste=None, private=None, parent=None):
        super().__init__(parent)
        self._copy = copy or pyperclip.copy
        self._copy_private = private or copy_private
        self._paste = paste or pyperclip.paste
        self._salt = secrets.token_bytes(16)
        self._digest = None  # chỉ nhớ mã băm, để khi khóa app không còn giữ mật khẩu
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.clear_if_ours)

    def _hash(self, text):
        return hashlib.sha256(self._salt + text.encode("utf-8", "surrogatepass")).digest()

    def copy_plain(self, text):
        self._copy(text)

    def copy_secret(self, text):
        self._copy_private(text)
        self._digest = self._hash(text)
        self._timer.start(self.TIMEOUT_MS)

    def clear_if_ours(self):
        if self._digest is None:
            return
        try:
            if self._hash(self._paste()) == self._digest:
                self._copy("")
        except Exception:  # app khác đang giữ clipboard, thử lại sau
            self._timer.start(self.RETRY_MS)
            return
        self._timer.stop()
        self._digest = None

    def clear_now(self):
        """Dùng khi thoát app: không còn vòng lặp sự kiện để chờ, nên thử vài lần ngay."""
        for _ in range(5):
            self.clear_if_ours()
            if self._digest is None:
                return
            time.sleep(0.05)
