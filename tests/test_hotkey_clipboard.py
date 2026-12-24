import ctypes
import subprocess
import sys
from pathlib import Path

import pytest

from app import autofill
from app.autofill import (MOD_ALT, MOD_CONTROL, MOD_SHIFT, WM_HOTKEY, GlobalHotkey, SecretClipboard,
                          parse_hotkey)

REAL_REGISTER = autofill.WindowsHotkeys.register


@pytest.mark.parametrize("text, expected", [
    ("Ctrl+Shift+A", (MOD_CONTROL | MOD_SHIFT, 0x41)),
    ("Ctrl+Alt+9", (MOD_CONTROL | MOD_ALT, 0x39)),
    ("Alt+F12", (MOD_ALT, 0x7B)),
])
def test_parse_hotkey(text, expected):
    assert parse_hotkey(text) == expected


@pytest.mark.parametrize("text", ["", "A", "Shift+A", "Ctrl+", "Ctrl+Meta+A", "Ctrl+F25", "Ctrl+Ă", "Ctrl++"])
def test_bad_hotkey(text):
    with pytest.raises(ValueError):
        parse_hotkey(text)


def test_real_windows_message_reaches_the_app(qtbot, monkeypatch):
    """Đăng ký thật một tổ hợp không ai dùng, rồi tự gửi WM_HOTKEY vào hàng đợi của luồng này."""
    monkeypatch.setattr(autofill.WindowsHotkeys, "register", staticmethod(REAL_REGISTER))
    hotkey = GlobalHotkey()
    if not hotkey.register("Ctrl+Alt+Shift+F23"):
        pytest.skip("Máy này có app khác giữ tổ hợp thử")
    thread = ctypes.windll.kernel32.GetCurrentThreadId()
    try:
        with qtbot.waitSignal(hotkey.pressed, timeout=2000):
            autofill.user32.PostThreadMessageW(thread, WM_HOTKEY, GlobalHotkey.ID, 0)
        other = GlobalHotkey()
        other.ID = 0x504E
        assert not other.register("Ctrl+Alt+Shift+F23")  # phím đang bị giữ thì báo được
    finally:
        hotkey.unregister()
    assert not hotkey.registered


def test_clipboard_clears_only_our_password(qtbot, clip):
    guard = SecretClipboard(clip.copy, clip.paste, clip.private)
    guard.TIMEOUT_MS = 10
    guard.copy_secret("mật khẩu giả")
    qtbot.waitUntil(lambda: clip.text == "")

    guard.copy_secret("mật khẩu giả")
    clip.text = "thứ người dùng vừa chép"
    qtbot.wait(50)
    assert clip.text == "thứ người dùng vừa chép"


def test_clipboard_on_exit(clip, qapp):
    guard = SecretClipboard(clip.copy, clip.paste, clip.private)
    guard.copy_secret("mật khẩu giả")
    guard.clear_now()
    assert clip.text == ""
    guard.copy_secret("mật khẩu giả")
    clip.text = "khác"
    guard.clear_now()
    assert clip.text == "khác"


def test_clipboard_does_not_remember_the_password(clip, qapp):
    guard = SecretClipboard(clip.copy, clip.paste, clip.private)
    guard.copy_secret("mật khẩu giả")
    assert "mật khẩu giả" not in repr(vars(guard))


def test_clipboard_retries_when_busy(qtbot, clip):
    failures = [OSError(), OSError()]

    def paste():
        if failures:
            raise failures.pop()
        return clip.text

    guard = SecretClipboard(clip.copy, paste, clip.private)
    guard.TIMEOUT_MS = guard.RETRY_MS = 5
    guard.copy_secret("mật khẩu giả")
    qtbot.waitUntil(lambda: clip.text == "")


def test_failed_private_copy_never_falls_back_to_the_normal_clipboard(clip, qapp):
    def broken(text):
        raise OSError

    guard = SecretClipboard(clip.copy, clip.paste, broken)
    with pytest.raises(OSError):
        guard.copy_secret("mật khẩu giả")
    assert clip.text == "" and clip.history == []


# Chạy trong tiến trình riêng, trên một window station riêng: ở đó có clipboard riêng,
# nên test gọi Windows thật mà không đụng tới clipboard của người dùng.
REAL_CLIPBOARD = r"""
import ctypes, sys
from ctypes import wintypes
u = ctypes.WinDLL("user32", use_last_error=True)
u.CreateWindowStationW.restype = u.CreateDesktopW.restype = wintypes.HANDLE
u.SetProcessWindowStation.argtypes = u.SetThreadDesktop.argtypes = [wintypes.HANDLE]
station = u.CreateWindowStationW(None, 0, 0x37F, None)
if not station or not u.SetProcessWindowStation(station):
    sys.exit(77)
desktop = u.CreateDesktopW("thu", None, None, 0, 0x1FF, None)
if not desktop or not u.SetThreadDesktop(desktop):
    sys.exit(77)

import pyperclip
from app import autofill

def snapshot():
    api = autofill.user32
    api.GetClipboardData.restype = wintypes.HANDLE
    api.GetClipboardData.argtypes = [wintypes.UINT]
    autofill.kernel32.GlobalSize.restype = ctypes.c_size_t
    autofill.kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
    assert api.OpenClipboard(None)
    found = {}
    for name in autofill.PRIVATE_FORMATS:
        handle = api.GetClipboardData(api.RegisterClipboardFormatW(name))
        if handle:
            size = autofill.kernel32.GlobalSize(handle)
            found[name] = ctypes.string_at(autofill.kernel32.GlobalLock(handle), size)
            autofill.kernel32.GlobalUnlock(handle)
    has_text = bool(api.IsClipboardFormatAvailable(autofill.CF_UNICODETEXT))
    api.CloseClipboard()
    return found, has_text

secret = "mật khẩu 🔑 giả"
pyperclip.copy("chữ thường")
assert snapshot() == ({}, True)

autofill.copy_private(secret)
found, has_text = snapshot()
assert set(found) == set(autofill.PRIVATE_FORMATS), found
assert all(value[:4] == bytes(4) for value in found.values())
assert has_text and pyperclip.paste() == secret

pyperclip.copy("")
assert snapshot() == ({}, False)

# Không gắn được dấu hiệu thì clipboard phải trống, không có mật khẩu
real = autofill._put_on_clipboard
def fail_on_last_flag(clipboard_format, data, calls=[]):
    calls.append(1)
    if len(calls) == 3:
        raise OSError
    real(clipboard_format, data)
autofill._put_on_clipboard = fail_on_last_flag
try:
    autofill.copy_private(secret)
    sys.exit("phải báo lỗi")
except OSError:
    pass
assert snapshot() == ({}, False)
print("dat")
"""


def test_real_windows_clipboard_is_marked_private():
    root = Path(__file__).resolve().parent.parent
    result = subprocess.run([sys.executable, "-X", "utf8", "-c", REAL_CLIPBOARD], cwd=root,
                            capture_output=True, text=True, encoding="utf-8", timeout=30)
    if result.returncode == 77:
        pytest.skip("Windows không cho tạo window station riêng")
    assert result.returncode == 0 and "dat" in result.stdout, result.stderr
