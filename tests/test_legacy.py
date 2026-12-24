"""Chuyển kho cũ. Mọi kho ở đây là kho giả tạo trong thư mục tạm.

Fixture `old` tự kiểm tra ở cuối mỗi test rằng file cũ không đổi một byte nào.
"""
import os
import shutil
import sqlite3
import unicodedata
from contextlib import closing
from dataclasses import replace

import bcrypt
import pytest
from cryptography.fernet import Fernet
from PySide6.QtWidgets import QFileDialog

from app import legacy
from app.legacy import LegacyError, LegacyWrongPassword
from app.ui.login import WelcomeView
from app.ui.migration_dialog import MigrationDialog
from app.vault import Account, Vault, VaultError

from tests.conftest import PASSWORD

OLD_PASSWORD, OLD_PIN = "mật khẩu cũ", "1234"
NEW_ORDER = ["title", "username", "password", "url", "note", "category", "is_favorite", "is_deleted"]
OLD_ORDER = ["title", "username", "password", "note", "category", "is_favorite", "url", "is_deleted"]
ROWS = [
    Account(title="Facebook", username="an@example.com", password="Giả-1!", url="https://facebook.com",
            note="ghi chú có dấu", category="Social", is_favorite=True),
    Account(title="Ngân hàng Mẫu", username="ần", password="mật khẩu 🔑 dài", category="Bank"),
    Account(title="Đã xóa", username="cu", password="x", note="trong thùng rác", is_deleted=True),
]


def hashed(text):
    return bcrypt.hashpw(text.encode()[:72], bcrypt.gensalt(4)).decode()


class OldVault:
    def __init__(self, path):
        self.path = path
        self.key = Fernet.generate_key().decode()
        path.parent.mkdir(parents=True, exist_ok=True)

    def build(self, rows=ROWS, columns=NEW_ORDER, raw=(), **config):
        defaults = {"master_hash": hashed(OLD_PASSWORD), "unlock_pin": hashed(OLD_PIN), "fernet_key": self.key,
                    "theme": "Light Mode", "auto_lock": "0", "human_typing": "1"}
        config = {k: v for k, v in {**defaults, **config}.items() if v is not None}
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("CREATE TABLE config (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            conn.executemany("INSERT INTO config VALUES (?, ?)", config.items())
            conn.execute(f"CREATE TABLE accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, {', '.join(columns)})")
            values = [[self.cell(row, name) for name in columns] for row in rows] + list(raw)
            conn.executemany(f"INSERT INTO accounts ({', '.join(columns)}) "
                             f"VALUES ({', '.join('?' * len(columns))})", values)
        self.before = legacy.fingerprint(self.path)
        return self.path

    def cell(self, row, name):
        value = getattr(row, name)
        if name == "password":
            return Fernet(self.key).encrypt(value.encode()).decode()
        return int(value) if isinstance(value, bool) else value


@pytest.fixture
def old(tmp_path):
    vault = OldVault(tmp_path / "bản cũ #1" / "vault.db")
    yield vault
    assert legacy.fingerprint(vault.path) == vault.before, "File cũ đã bị sửa"
    assert os.listdir(vault.path.parent) == ["vault.db"]


@pytest.fixture
def target(tmp_path):
    return tmp_path / "moi" / "vault.db"


def plain(accounts):
    return sorted((replace(a, id="") for a in accounts), key=lambda a: a.title)


def migrated(old, target, secret=OLD_PASSWORD):
    vault = legacy.migrate(old.path, secret, PASSWORD, target)
    again = Vault(target)
    again.unlock(PASSWORD)
    assert again.all_accounts() == vault.all_accounts()
    assert os.listdir(target.parent) == ["vault.db"]
    return again


@pytest.mark.parametrize("columns", [NEW_ORDER, OLD_ORDER], ids=["url trước note", "url ở cuối"])
def test_both_column_orders(old, target, columns):
    old.build(columns=columns)
    assert plain(migrated(old, target).all_accounts()) == plain(ROWS)


@pytest.mark.parametrize("missing", [["url"], ["is_deleted"], ["url", "is_deleted"], ["note", "category", "is_favorite"]])
def test_missing_columns(old, target, missing):
    old.build(columns=[c for c in NEW_ORDER if c not in missing])
    default = Account()
    expected = [replace(a, **{name: getattr(default, name) for name in missing}) for a in ROWS]
    assert plain(migrated(old, target).all_accounts()) == plain(expected)


def test_null_values(old, target):
    token = Fernet(old.key).encrypt("giả".encode()).decode()
    old.build(rows=[], raw=[["Chỉ có tên", None, token, None, None, None, None, None]])
    [account] = migrated(old, target).all_accounts()
    assert replace(account, id="") == Account(title="Chỉ có tên", password="giả")


@pytest.mark.parametrize("key", [None, "x"], ids=["chưa có khóa", "có khóa"])
def test_empty_vault(old, target, key):
    old.build(rows=[], fernet_key=key)
    assert migrated(old, target).all_accounts() == []


def test_settings_move_but_pin_does_not(old, target):
    old.build(autofill_delay="2", hotkey="Ctrl+Alt+P")
    vault = migrated(old, target)
    assert vault.get_pref("theme") == "light"
    assert [vault.setting(k) for k in ("auto_lock", "human_typing", "autofill_delay", "hotkey", "pin")] == [
        False, True, 2, "Ctrl+Alt+P", None]


def test_strange_settings_are_ignored(old, target):
    old.build(autofill_delay="99", hotkey="A", theme="Hồng", auto_lock="?")
    vault = migrated(old, target)
    assert vault.setting("autofill_delay") == 3 and vault.setting("hotkey") == "Ctrl+Shift+A"
    assert vault.setting("auto_lock") is True and vault.get_pref("theme") is None


def test_old_pin_also_works(old, target):
    old.build()
    assert len(migrated(old, target, OLD_PIN).all_accounts()) == 3


@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_accented_old_password_in_either_form(old, target, form):
    old.build(master_hash=hashed(unicodedata.normalize(form, OLD_PASSWORD)))
    assert len(migrated(old, target).all_accounts()) == 3


def test_old_password_longer_than_72_bytes(old, target):
    long_password = "mật khẩu rất dài " * 10
    old.build(master_hash=hashed(long_password))
    assert len(migrated(old, target, long_password).all_accounts()) == 3


@pytest.mark.parametrize("secret", ["sai", "", "1235"])
def test_wrong_password_creates_nothing(old, target, secret):
    old.build()
    with pytest.raises(LegacyWrongPassword):
        legacy.migrate(old.path, secret, PASSWORD, target)
    assert not target.exists()


def test_removed_pin_cannot_be_used(old, target):
    old.build(unlock_pin="")
    with pytest.raises(LegacyWrongPassword):
        legacy.migrate(old.path, "", PASSWORD, target)


@pytest.mark.parametrize("token", ["rác", "", "gAAAAA"])
def test_broken_entry_is_named_and_stops_everything(old, target, token):
    old.build(raw=[["Mục hỏng", "u", token, "", "", "", 0, 0]])
    with pytest.raises(LegacyError, match="Mục hỏng"):
        legacy.migrate(old.path, OLD_PASSWORD, PASSWORD, target)
    assert not target.exists()


@pytest.mark.parametrize("key", [None, "không phải khóa"])
def test_missing_or_broken_key(old, target, key):
    old.build(fernet_key=key)
    with pytest.raises(LegacyError):
        legacy.migrate(old.path, OLD_PASSWORD, PASSWORD, target)
    assert not target.exists()


@pytest.mark.parametrize("where", ["app.vault.os.replace", "app.vault.Vault._write_new",
                                   "app.vault.Vault.open_with_key", "app.vault.crypto.seal"])
def test_failure_midway_leaves_no_new_file(old, target, monkeypatch, where):
    old.build()

    def broken(*args, **kwargs):
        raise OSError("ổ đĩa đầy")

    monkeypatch.setattr(where, broken)
    with pytest.raises(OSError):
        legacy.migrate(old.path, OLD_PASSWORD, PASSWORD, target)
    assert os.listdir(target.parent) == []


def test_mismatch_after_writing_is_caught(old, target, monkeypatch):
    """Giả sử có lỗi làm rơi một trường khi ghi: bước so lại phải phát hiện."""
    old.build()
    original = Account.to_dict
    monkeypatch.setattr(Account, "to_dict", lambda self: {**original(self), "note": ""})
    with pytest.raises(VaultError, match="không khớp"):
        legacy.migrate(old.path, OLD_PASSWORD, PASSWORD, target)
    assert os.listdir(target.parent) == []


def test_never_overwrites_an_existing_vault(old, target):
    old.build()
    Vault.create(target, PASSWORD, [Account(title="Đang có", password="x")])
    before = target.read_bytes()
    with pytest.raises(VaultError):
        legacy.migrate(old.path, OLD_PASSWORD, PASSWORD, target)
    assert target.read_bytes() == before


def test_weak_new_password(old, target):
    old.build()
    with pytest.raises(VaultError, match="12"):
        legacy.migrate(old.path, OLD_PASSWORD, "ngắn", target)
    assert not target.exists()


def test_leftover_temp_file_is_replaced(old, target):
    old.build()
    target.parent.mkdir()
    target.with_name("vault.db.tmp").write_bytes(b"con sot lai")
    assert len(migrated(old, target).all_accounts()) == 3


def test_finding_old_vaults(old, target, tmp_path, monkeypatch):
    old.build()
    assert legacy.find() is None
    monkeypatch.chdir(old.path.parent)
    assert legacy.find() == old.path
    legacy.migrate(old.path, OLD_PASSWORD, PASSWORD, target)
    monkeypatch.chdir(target.parent)
    assert legacy.find() is None and not legacy.is_legacy(target)  # kho mới không bị nhận nhầm


@pytest.mark.parametrize("content", [b"", b"khong phai sqlite" * 100])
def test_other_files_are_not_old_vaults(tmp_path, content):
    path = tmp_path / "la.db"
    path.write_bytes(content)
    assert not legacy.is_legacy(path) and not legacy.is_legacy(tmp_path / "khong-co.db")
    with pytest.raises(LegacyError):
        legacy.migrate(path, "", PASSWORD, tmp_path / "moi.db")


def test_locked_old_vault_reports_cleanly(old, target):
    """App cũ đang ghi dở: báo lỗi chứ không treo hay hỏng."""
    old.build()
    with closing(sqlite3.connect(old.path)) as busy:
        busy.execute("BEGIN EXCLUSIVE")
        with pytest.raises(LegacyError):
            legacy.read(old.path, OLD_PASSWORD)
        busy.rollback()


# -------------------------------------------------------------- xóa file kho cũ

@pytest.fixture
def moved(tmp_path, target):
    old = OldVault(tmp_path / "xoa" / "vault.db")
    old.build()
    return old, legacy.migrate(old.path, OLD_PASSWORD, PASSWORD, target)


def test_old_file_is_deleted_only_after_a_backup(moved):
    old, vault = moved
    assert legacy.old_file(vault) == old.path
    with pytest.raises(LegacyError, match="sao lưu"):
        legacy.delete_old_file(vault)
    vault.set_settings(last_backup_at="2026-01-01")
    legacy.delete_old_file(vault)
    assert not old.path.exists() and legacy.old_file(vault) is None
    with pytest.raises(LegacyError):
        legacy.delete_old_file(vault)


def test_old_file_with_newer_data_is_never_deleted(moved):
    old, vault = moved
    vault.set_settings(last_backup_at="2026-01-01")
    with closing(sqlite3.connect(old.path)) as conn, conn:
        conn.execute("UPDATE accounts SET note = 'sửa sau khi chuyển'")
    with pytest.raises(LegacyError, match="thay đổi"):
        legacy.delete_old_file(vault)
    assert old.path.exists()


# ------------------------------------------------- lần ghi trước của app cũ chưa xong

@pytest.fixture
def unfinished(tmp_path):
    """Kho giả bị ngắt giữa lúc ghi: chép cả file kho lẫn file -journal khi transaction còn dở."""
    old = OldVault(tmp_path / "goc" / "vault.db")
    old.build()
    folder = tmp_path / "app"  # chỗ app tự tìm kho cũ khi chạy test
    folder.mkdir()
    with closing(sqlite3.connect(old.path)) as conn:
        conn.execute("PRAGMA synchronous = OFF")
        conn.execute("UPDATE accounts SET note = 'đang ghi dở'")
        for name in ("vault.db", "vault.db-journal"):
            shutil.copyfile(old.path.with_name(name), folder / name)
        conn.rollback()
    path = folder / "vault.db"
    before = {p.name: legacy.fingerprint(p) for p in folder.iterdir()}
    assert len(before) == 2
    yield path
    assert {p.name: legacy.fingerprint(p) for p in folder.iterdir()} == before, "File cũ đã bị sửa"


def test_unfinished_old_vault_is_still_recognised(unfinished, target):
    assert legacy.is_legacy(unfinished)
    assert legacy.find() == unfinished
    with pytest.raises(LegacyError, match="-journal"):
        legacy.migrate(unfinished, OLD_PASSWORD, PASSWORD, target)
    assert not target.exists()


def test_unfinished_old_vault_is_explained_on_screen(unfinished, controller, messages, qtbot, monkeypatch):
    welcome = WelcomeView(controller.session)
    qtbot.addWidget(welcome)
    assert welcome.legacy_path == unfinished
    monkeypatch.setattr(MigrationDialog, "exec", lambda dialog: pytest.fail("đừng bắt gõ mật khẩu rồi mới báo"))
    welcome.btn_migrate.click()
    assert "-journal" in messages[-1][1] and "mở app cũ" in messages[-1][1]
    messages.clear()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(unfinished), ""))
    welcome.btn_choose.click()
    assert "-journal" in messages[-1][1] and "Không đúng loại file" not in [title for title, _ in messages]


def test_other_file_with_a_journal_is_still_refused(tmp_path):
    path = tmp_path / "la.db"
    path.write_bytes(b"khong phai sqlite" * 100)
    path.with_name("la.db-journal").write_bytes(b"x" * 600)
    assert not legacy.is_legacy(path)


def test_new_vault_with_a_journal_is_not_an_old_vault(target):
    Vault.create(target, PASSWORD)
    target.with_name("vault.db-journal").write_bytes(b"x" * 600)
    assert not legacy.is_legacy(target)
