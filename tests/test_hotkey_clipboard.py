import ctypes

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
    guard = SecretClipboard(clip.copy, clip.paste)
    guard.TIMEOUT_MS = 10
    guard.copy_secret("mật khẩu giả")
    qtbot.waitUntil(lambda: clip.text == "")

    guard.copy_secret("mật khẩu giả")
    clip.text = "thứ người dùng vừa chép"
    qtbot.wait(50)
    assert clip.text == "thứ người dùng vừa chép"


def test_clipboard_on_exit(clip, qapp):
    guard = SecretClipboard(clip.copy, clip.paste)
    guard.copy_secret("mật khẩu giả")
    guard.clear_now()
    assert clip.text == ""
    guard.copy_secret("mật khẩu giả")
    clip.text = "khác"
    guard.clear_now()
    assert clip.text == "khác"


def test_clipboard_does_not_remember_the_password(clip, qapp):
    guard = SecretClipboard(clip.copy, clip.paste)
    guard.copy_secret("mật khẩu giả")
    assert "mật khẩu giả" not in repr(vars(guard))


def test_clipboard_retries_when_busy(qtbot, clip):
    failures = [OSError(), OSError()]

    def paste():
        if failures:
            raise failures.pop()
        return clip.text

    guard = SecretClipboard(clip.copy, paste)
    guard.TIMEOUT_MS = guard.RETRY_MS = 5
    guard.copy_secret("mật khẩu giả")
    qtbot.waitUntil(lambda: clip.text == "")
