"""Nơi lưu kho, thư mục của app và tài nguyên đi kèm."""
import os
import sys
from pathlib import Path


def data_dir():
    base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    return Path(base) / "PasswordManager"


def vault_path():
    return data_dir() / "vault.db"


def app_dir():
    """Thư mục chứa file exe, hoặc chứa main.py khi chạy từ code."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def asset(*parts):
    """File trong assets/. Bản exe giải nén chúng vào thư mục tạm sys._MEIPASS."""
    base = getattr(sys, "_MEIPASS", None) or Path(__file__).resolve().parent.parent
    return Path(base, "assets", *parts)
