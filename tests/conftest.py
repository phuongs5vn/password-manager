import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import keyboard
import pytest


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Mọi test chạy trong thư mục tạm, không chạm kho thật và không gõ phím thật."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "localappdata"))
    monkeypatch.chdir(tmp_path)

    def blocked(*args, **kwargs):
        raise AssertionError("Test không được đụng tới bàn phím thật")

    for name in ("write", "send", "press", "release", "hook"):
        monkeypatch.setattr(keyboard, name, blocked)
    return tmp_path
