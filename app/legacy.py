"""Đọc kho kiểu cũ (bản v1.0) và chuyển sang kho mới.

File cũ luôn được mở ở chế độ chỉ đọc. Nó còn nguyên vẹn chính là bản sao lưu.
"""
import hashlib
import sqlite3
import unicodedata
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

import bcrypt
from cryptography.fernet import Fernet, InvalidToken

from app import paths
from app.autofill import parse_hotkey
from app.vault import Account, Vault, VaultError

THEMES = {"Dark Mode": "dark", "Light Mode": "light"}


class LegacyError(VaultError):
    pass


class LegacyWrongPassword(LegacyError):
    def __init__(self):
        super().__init__("Mật khẩu chính hoặc mã PIN của kho cũ chưa đúng.")


@dataclass
class LegacyData:
    accounts: list = field(default_factory=list)
    settings: dict = field(default_factory=dict)
    prefs: dict = field(default_factory=dict)


def _connect(path, options=""):
    conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro" + options, uri=True, timeout=1)
    conn.row_factory = sqlite3.Row
    return conn


def _tables(conn):
    return {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _has_journal(path):
    return Path(str(path) + "-journal").exists()


def _unreadable(path):
    hint = ""
    if _has_journal(path):
        hint = " Cạnh nó có file -journal, nghĩa là lần ghi trước chưa xong. Hãy mở app cũ một lần rồi đóng lại."
    return LegacyError("Không đọc được file kho cũ." + hint)


def is_legacy(path):
    """Có phải kho của bản cũ không, kể cả khi lần ghi trước chưa xong nên chưa đọc được."""
    # SQLite không chịu đọc file còn ghi dở. immutable bỏ qua -journal, chỉ dùng để xem tên bảng.
    for options in ("", "&immutable=1") if _has_journal(path) else ("",):
        try:
            with closing(_connect(path, options)) as conn:
                tables = _tables(conn)
            return "accounts" in tables and "meta" not in tables
        except (sqlite3.Error, OSError):
            pass
    return False


def check_readable(path):
    """Báo LegacyError kèm gợi ý nếu chưa đọc được, để người dùng khỏi gõ mật khẩu vô ích."""
    try:
        with closing(_connect(path)) as conn:
            _tables(conn)
    except (sqlite3.Error, OSError) as error:
        raise _unreadable(path) from error


def find():
    """Kho cũ cạnh file chạy hoặc trong thư mục hiện tại, None nếu không có."""
    for folder in (paths.app_dir(), Path.cwd()):
        path = folder / "vault.db"
        if path.is_file() and is_legacy(path):
            return path
    return None


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _matches(secret, hashed):
    # Bản cũ băm đúng chuỗi được gõ vào, còn bộ gõ có thể tạo chữ có dấu theo hai cách
    for text in {secret, unicodedata.normalize("NFC", secret), unicodedata.normalize("NFD", secret)}:
        try:
            if bcrypt.checkpw(text.encode("utf-8")[:72], hashed.encode("utf-8")):
                return True
        except ValueError:  # mã băm hỏng
            return False
    return False


def _text(value):
    if value is None:
        return ""
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)


def _flag(value):
    return _text(value) not in ("", "0")


def _read_accounts(conn, key):
    """Đọc theo tên cột, nên thứ tự cột và việc thiếu cột đều không sao."""
    rows = conn.execute("SELECT * FROM accounts").fetchall()
    if rows and not key:
        raise LegacyError("Kho cũ thiếu khóa giải mã nên không đọc được mật khẩu.")
    try:
        fernet = Fernet(key) if rows else None
    except ValueError:
        raise LegacyError("Khóa giải mã trong kho cũ bị hỏng.") from None
    accounts, broken = [], []
    for row in rows:
        data = dict(zip(row.keys(), row))
        title = _text(data.get("title"))
        token = data.get("password")
        try:
            password = "" if token is None else fernet.decrypt(_text(token).encode()).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError):
            broken.append(title or "(không tên)")
            continue
        accounts.append(Account(
            title=title, password=password, username=_text(data.get("username")),
            url=_text(data.get("url")), note=_text(data.get("note")), category=_text(data.get("category")),
            is_favorite=_flag(data.get("is_favorite")), is_deleted=_flag(data.get("is_deleted"))))
    if broken:
        raise LegacyError("Chưa chuyển gì cả, vì không giải mã được các mục sau trong kho cũ: "
                          + ", ".join(broken))
    return accounts


def _read_settings(config):
    settings, prefs = {}, {}
    for name in ("auto_lock", "human_typing"):
        if config.get(name) in ("0", "1"):
            settings[name] = config[name] == "1"
    if config.get("autofill_delay") in ("1", "2", "3"):
        settings["autofill_delay"] = int(config["autofill_delay"])
    try:
        parse_hotkey(config["hotkey"])
        settings["hotkey"] = config["hotkey"]
    except (KeyError, ValueError):
        pass
    if config.get("theme") in THEMES:
        prefs["theme"] = THEMES[config["theme"]]
    return settings, prefs


def read(path, secret):
    """Kiểm tra mật khẩu hoặc PIN cũ rồi đọc toàn bộ kho cũ, gồm cả thùng rác."""
    try:
        with closing(_connect(path)) as conn:
            conn.execute("BEGIN")  # đọc mọi bảng ở cùng một thời điểm
            tables = _tables(conn)
            if "accounts" not in tables or "meta" in tables:
                raise LegacyError("File này không phải kho của bản cũ.")
            config = {}
            if "config" in tables:
                config = {_text(k): _text(v) for k, v in conn.execute("SELECT key, value FROM config")}
            hashes = [config[name] for name in ("master_hash", "unlock_pin") if config.get(name)]
            if hashes and not any(_matches(secret, hashed) for hashed in hashes):
                raise LegacyWrongPassword
            accounts = _read_accounts(conn, config.get("fernet_key"))
    except sqlite3.Error as error:
        raise _unreadable(path) from error
    return LegacyData(accounts, *_read_settings(config))


def migrate(path, secret, new_password, destination=None):
    """Chuyển kho cũ sang file mới và trả về kho mới đang mở. Lỗi ở đâu thì kho cũ vẫn nguyên.

    Vault.create ghi vào file tạm, mở lại bằng mật khẩu mới, so từng trường rồi mới đặt vào chỗ.
    """
    path = Path(path).resolve()
    try:
        before = fingerprint(path)
        data = read(path, secret)
        if fingerprint(path) != before:
            raise LegacyError("Kho cũ vừa thay đổi trong lúc đọc. Hãy đóng app cũ rồi thử lại.")
    except OSError as error:
        raise LegacyError("Không đọc được file kho cũ.") from error
    data.settings["legacy_file"] = {"path": str(path), "sha256": before}
    return Vault.create(destination, new_password, data.accounts, data.settings, data.prefs)


def old_file(vault):
    """Đường dẫn file cũ đã chuyển, None nếu không có hoặc đã bị xóa hay dời đi."""
    info = vault.setting("legacy_file")
    path = Path(info["path"]) if info else None
    return path if path and path.is_file() else None


def delete_old_file(vault):
    """Xóa file cũ theo yêu cầu của người dùng, chỉ khi nó đúng là file đã chuyển và chưa đổi."""
    path = old_file(vault)
    if path is None:
        raise LegacyError("Không còn file kho cũ ở chỗ cũ.")
    if not vault.setting("last_backup_at"):
        raise LegacyError("Hãy tạo một bản sao lưu mã hóa trước khi xóa file cũ.")
    if fingerprint(path) != vault.setting("legacy_file")["sha256"]:
        raise LegacyError("File cũ đã thay đổi sau khi chuyển, có thể có dữ liệu mới trong đó. "
                          "App không xóa file này.")
    path.unlink()
    try:
        vault.set_settings(legacy_file=None)
    except VaultError:
        pass  # file đã xóa thật rồi, đừng báo ngược lại; old_file() tự thấy nó không còn
