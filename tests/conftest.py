import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import keyboard
import pyperclip
import pytest

from app import autofill, crypto, paths
from app.autofill import Autofill, GlobalHotkey, SecretClipboard, Window
from app.session import Session
from app.ui import dialogs, theme
from app.ui.controller import AppController
from app.ui.login import WelcomeView
from app.vault import Account

PASSWORD = "cum tu gia de thu nghiem"
REAL_KDF = dict(crypto.KDF)
SAMPLE = Account(title="Facebook", username="an@example.com", password="Giả-1!", url="https://facebook.com",
                 note="ghi chú có dấu", category="Bank", is_favorite=True)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Mọi test chạy trong thư mục tạm, không chạm kho thật, phím thật hay clipboard thật."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "localappdata"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path / "app")

    def blocked(*args, **kwargs):
        raise AssertionError("Test không được đụng tới bàn phím hay clipboard thật")

    for name in ("write", "send", "press", "release", "hook"):
        monkeypatch.setattr(keyboard, name, blocked)
    for name in ("copy", "paste"):
        monkeypatch.setattr(pyperclip, name, blocked)
    monkeypatch.setattr(autofill, "copy_private", blocked)
    monkeypatch.setattr(autofill.WindowsHotkeys, "register", blocked)
    # Mức thấp nhất app chấp nhận, để test chạy nhanh
    monkeypatch.setattr(crypto, "KDF", {"memory_kib": 19 * 1024, "iterations": 1, "lanes": 1})
    return tmp_path


@pytest.fixture(scope="session", autouse=True)
def themed(qapp):
    theme.setup("dark")


class FakeHotkeys:
    """Thay cho RegisterHotKey. taken là các phím app khác đang giữ."""

    def __init__(self):
        self.active = []
        self.taken = set()

    def register(self, hotkey_id, mods, vk):
        if (mods, vk) in self.taken:
            return False
        self.active.append((mods, vk))
        return True

    def unregister(self, hotkey_id):
        self.active.pop()


class FakeDesktop:
    """Bàn phím và các cửa sổ giả. on_key chạy sau mỗi phím để mô phỏng người dùng xen vào."""

    def __init__(self):
        self.window = Window(100, "Đăng nhập", 999_999)
        self.keys = []
        self.on_key = lambda count: None
        self.on_sleep = lambda: None
        self.held = 0

    def write_char(self, char):
        self.keys.append(char)
        self.on_key(len(self.keys))

    def press_key(self, name):
        self.keys.append(f"<{name}>")
        self.on_key(len(self.keys))

    def foreground(self):
        return self.window

    def sleep(self, seconds):
        self.on_sleep()

    def modifiers_down(self):
        self.held -= 1
        return self.held >= 0

    def options(self):
        return {name: getattr(self, name) for name in
                ("write_char", "press_key", "foreground", "sleep", "modifiers_down")}


class FakeClipboard:
    """history là những gì Win+V sẽ giữ lại."""

    def __init__(self):
        self.text = ""
        self.history = []

    def copy(self, text):
        self.text = text
        self.history.append(text)

    def private(self, text):
        self.text = text

    def paste(self):
        return self.text


@pytest.fixture
def desktop():
    return FakeDesktop()


@pytest.fixture
def clip():
    return FakeClipboard()


@pytest.fixture
def messages(monkeypatch):
    """Ghi lại hộp thoại thay vì mở. Đặt messages.answer và messages.secrets để trả lời."""
    class Messages(list):
        answer = True
        secrets = []

    log = Messages()
    for name in ("info", "warn"):
        monkeypatch.setattr(dialogs, name, lambda parent, title, text: log.append((title, text)))
    monkeypatch.setattr(dialogs, "ask", lambda parent, title, text, *a: log.append((title, text)) or log.answer)
    monkeypatch.setattr(dialogs, "ask_secret", lambda *a: log.secrets.pop(0) if log.secrets else None)
    return log


@pytest.fixture
def controller(qtbot, qapp, desktop, clip, messages):
    session = Session()
    app = AppController(
        session,
        Autofill(lambda: session.is_open, second_ms=5, **desktop.options()),
        GlobalHotkey(FakeHotkeys()),
        SecretClipboard(clip.copy, clip.paste, clip.private),
    )
    app.start()
    yield app
    app.shutdown()
    qapp.removeEventFilter(app._activity)
    session.inactivity_timer.stop()
    for window in (app.login, app.window):
        if window is not None:
            window.close()


def unlock(controller):
    login = controller.login
    if isinstance(login, WelcomeView):
        login.form.first.setText(PASSWORD)
        login.form.second.setText(PASSWORD)
        login.form.understood.setChecked(True)
        login.create()
    else:
        login.password_input.setText(PASSWORD)
        login.process_auth()
    return controller.window.vault_page


@pytest.fixture
def dash(controller):
    """Trang Kho đang mở, có sẵn một tài khoản mẫu đang được chọn."""
    page = unlock(controller)
    page.vault.save(SAMPLE)
    page.load_data()
    page.table.setCurrentCell(0, 1)
    return page
