"""Đọc ghi kho. Mọi nơi khác chỉ làm việc với Account, không viết SQL."""
import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace

from app import paths
from app.crypto import CryptoManager

DEFAULT_SETTINGS = {
    "auto_lock": True,
    "human_typing": False,
    "autofill_delay": 3,
    "hotkey": "Ctrl+Shift+A",
}
COLUMNS = {
    "title": "TEXT NOT NULL", "username": "TEXT", "password": "TEXT NOT NULL", "url": "TEXT",
    "note": "TEXT", "category": "TEXT", "is_favorite": "INTEGER DEFAULT 0",
    "is_deleted": "INTEGER DEFAULT 0",
}


class VaultLocked(Exception):
    """Kho đang khóa."""


@dataclass
class Account:
    id: str = ""
    title: str = ""
    username: str = ""
    password: str = ""
    url: str = ""
    note: str = ""
    category: str = ""
    is_favorite: bool = False
    is_deleted: bool = False


def init_db():
    with closing(sqlite3.connect(paths.DB_PATH)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        columns = ", ".join(f"{name} {kind}" for name, kind in COLUMNS.items())
        conn.execute("CREATE TABLE IF NOT EXISTS accounts "
                     f"(id INTEGER PRIMARY KEY AUTOINCREMENT, {columns})")
        have = {row[1] for row in conn.execute("PRAGMA table_info(accounts)")}
        for name in ("url", "is_deleted"):
            if name not in have:
                conn.execute(f"ALTER TABLE accounts ADD COLUMN {name} {COLUMNS[name]}")


class ConfigManager:
    @staticmethod
    def get(key, default=""):
        with closing(sqlite3.connect(paths.DB_PATH)) as conn:
            row = conn.execute("SELECT value FROM config WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    @staticmethod
    def set(key, value):
        with closing(sqlite3.connect(paths.DB_PATH)) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)", (key, str(value)))


class Vault:
    def __init__(self):
        self.is_open = False

    def _require_open(self):
        if not self.is_open:
            raise VaultLocked

    @staticmethod
    def _account(row):
        values = {name: row[name] if row[name] is not None else "" for name in COLUMNS}
        values["password"] = CryptoManager.decrypt(values["password"])
        values["is_favorite"] = bool(values["is_favorite"])
        values["is_deleted"] = bool(values["is_deleted"])
        return Account(id=str(row["id"]), **values)

    def _select(self, where, args=()):
        self._require_open()
        with closing(sqlite3.connect(paths.DB_PATH)) as conn:
            conn.row_factory = sqlite3.Row  # đọc theo tên cột, thứ tự cột không còn quan trọng
            return [self._account(row) for row in
                    conn.execute(f"SELECT * FROM accounts WHERE {where}", args)]

    def _execute(self, sql, rows):
        self._require_open()
        with closing(sqlite3.connect(paths.DB_PATH)) as conn, conn:
            conn.executemany(sql, rows)

    def accounts(self, deleted=False):
        found = self._select("COALESCE(is_deleted, 0) = ?", (int(deleted),))
        return sorted(found, key=lambda a: (not a.is_favorite, a.title.casefold()))

    def get(self, account_id):
        found = self._select("id = ?", (account_id,))
        if not found:
            raise KeyError("Không tìm thấy tài khoản.")
        return found[0]

    def add_many(self, accounts):
        names = list(COLUMNS)
        rows = [[getattr(a, name) for name in names] for a in
                (replace(a, password=CryptoManager.encrypt(a.password)) for a in accounts)]
        self._execute(f"INSERT INTO accounts ({', '.join(names)}) "
                      f"VALUES ({', '.join('?' * len(names))})", rows)

    def save(self, account):
        if not account.id:
            return self.add_many([account])
        names = list(COLUMNS)
        account = replace(account, password=CryptoManager.encrypt(account.password))
        self._execute(f"UPDATE accounts SET {', '.join(n + '=?' for n in names)} WHERE id=?",
                      [[getattr(account, name) for name in names] + [account.id]])

    def set_deleted(self, account_id, deleted):
        self._execute("UPDATE accounts SET is_deleted=? WHERE id=?", [(int(deleted), account_id)])

    def delete(self, account_id):
        self._execute("DELETE FROM accounts WHERE id=?", [(account_id,)])

    def empty_trash(self):
        self._execute("DELETE FROM accounts WHERE is_deleted = ?", [(1,)])

    def setting(self, key):
        default = DEFAULT_SETTINGS[key]
        text = ConfigManager.get(key, None)
        if text is None:
            return default
        if isinstance(default, bool):
            return text == "1"
        return type(default)(text)

    def set_settings(self, **values):
        for key, value in values.items():
            ConfigManager.set(key, int(value) if isinstance(value, bool) else value)
