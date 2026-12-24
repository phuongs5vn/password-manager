"""Tự điền, phím tắt toàn hệ thống và clipboard. Không phụ thuộc widget."""
import ctypes
import hashlib
import os
import secrets
import threading
import time
from ctypes import wintypes

import pyperclip
from PySide6.QtCore import (QAbstractNativeEventFilter, QCoreApplication, QObject, Qt,
                            QTimer, Signal)

from app import matching
from app.typist import Outcome, Target, Typist, settle
from app.windows import foreground_window, kernel32, program_name, user32

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]


class Autofill(QObject):
    """Đếm ngược, xem cửa sổ đích, chờ giao diện chọn tài khoản, rồi gõ ở luồng riêng.

    Sau ready(target), nơi nhận phải gọi type() hoặc cancel().
    """

    changed = Signal()
    ready = Signal(object)
    finished = Signal(object)
    _seen = Signal(int, object)
    _typed = Signal(object)

    def __init__(self, is_unlocked, *, second_ms=1000, reader=None, program=program_name,
                 foreground=foreground_window, sleep=time.sleep, parent=None, **typist_options):
        super().__init__(parent)
        self._is_unlocked = is_unlocked
        self._reader = reader
        self._program = program
        self._foreground = foreground
        self._sleep = sleep
        self._typist_options = dict(typist_options, reader=reader, foreground=foreground, sleep=sleep)
        self._typist = None
        self._looks = 0       # số thứ tự lần xem cửa sổ, để bỏ qua câu trả lời của lần đã hủy
        self._looking = False
        self._target = None   # đang chờ giao diện chọn tài khoản cho cửa sổ này
        self.remaining = 0
        self._timer = QTimer(self)
        self._timer.setInterval(second_ms)
        self._timer.timeout.connect(self._tick)
        self._seen.connect(self._on_seen, Qt.QueuedConnection)
        self._typed.connect(self._finish, Qt.QueuedConnection)

    @property
    def counting(self):
        return self._timer.isActive()

    @property
    def choosing(self):
        return self._target is not None

    @property
    def active(self):
        return self.counting or self._looking or self.choosing or self._typist is not None

    def start(self, delay=0):
        """delay là số giây chờ, 0 thì xem cửa sổ đang mở ngay lúc này."""
        if self.active or not self._is_unlocked():
            return False
        if delay:
            self.remaining = delay
            self._timer.start()
            self.changed.emit()
        else:
            self._look()
        return True

    def cancel(self):
        if self._typist is not None:
            self._typist.cancel()
        elif self.active:
            self._finish(Outcome.CANCELLED if self._is_unlocked() else Outcome.LOCKED)

    def _tick(self):
        self.remaining -= 1
        if self.remaining > 0:
            self.changed.emit()
            return
        self._timer.stop()
        self._look()

    def _look(self):
        if not self._is_unlocked():
            return self._finish(Outcome.LOCKED)
        window = self._foreground()
        if window is None:
            return self._finish(Outcome.NO_WINDOW)
        if window.pid == os.getpid():
            return self._finish(Outcome.OWN_WINDOW)
        self._looks += 1
        self._looking = True
        threading.Thread(target=self._inspect, args=(self._looks, window), daemon=True).start()
        self.changed.emit()

    def _inspect(self, number, window):
        """Chạy ở luồng riêng vì UI Automation có thể trả lời chậm."""
        program, seen = "", None
        try:
            program = self._program(window.pid)
            if self._reader is not None:
                self._reader.begin()
                seen = settle(self._reader.focused, program, self._sleep)
        except Exception:
            pass  # không đọc được thì coi như chỉ biết tiêu đề
        _emit(self._seen, number, Target(window, program, seen))

    def _on_seen(self, number, target):
        if number != self._looks or not self._looking:
            return
        self._looking = False
        window = self._foreground()
        if not self._is_unlocked():
            self._finish(Outcome.LOCKED)
        elif window is None or window.handle != target.window.handle:
            self._finish(Outcome.WINDOW_CHANGED)
        elif matching.is_browser_ui(target.field, target.program):
            self._finish(Outcome.BROWSER_UI)
        else:
            self._target = target
            self.changed.emit()
            self.ready.emit(target)

    def type(self, fill, human=False, bring_front=False):
        target, self._target = self._target, None
        if target is None:
            return
        self._typist = Typist(is_unlocked=self._is_unlocked, **self._typist_options)
        threading.Thread(target=self._run, args=(self._typist, fill, target, human, bring_front),
                         daemon=True).start()
        self.changed.emit()

    def _run(self, typist, *job):
        _emit(self._typed, typist.run(*job))

    def _finish(self, outcome):
        self._timer.stop()
        self._looking = False
        self._target = None
        self._typist = None
        self.remaining = 0
        self.changed.emit()
        self.finished.emit(outcome)


def _emit(signal, *values):
    try:
        signal.emit(*values)
    except RuntimeError:
        pass  # app đang thoát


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
