import json
import os
import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from app import crypto
from app.vault import Account, Vault, VaultCorrupt, VaultError, VaultLocked, WrongPassword

from tests.conftest import PASSWORD, REAL_KDF

ACCOUNTS = [
    Account(title="NganHangMau", username="nguoidung.mau", password="BiMat-7f3a", url="https://mau.example",
            note="GhiChuRieng", category="Bank", is_favorite=True, created_at="2026-01-02T03:04:05+00:00"),
    Account(title="Tiếng Việt có dấu", username="ần", password="mật khẩu 🔑", note="hai\ndòng"),
    Account(title="DaXoa", password="cu-9c1e", is_deleted=True),
]


@pytest.fixture
def vault(tmp_path):
    vault = Vault.create(tmp_path / "kho có dấu #1" / "vault.db", PASSWORD, ACCOUNTS, {"autofill_delay": 2},
                         {"theme": "light"})
    return vault


def rows(vault, sql, *args):
    with closing(sqlite3.connect(vault.path)) as conn, conn:
        return conn.execute(sql, args).fetchall()


def plain(accounts):
    return sorted((replace(a, id="") for a in accounts), key=lambda a: a.title)


def reopen(vault, password=PASSWORD):
    other = Vault(vault.path)
    other.unlock(password)
    return other


def test_roundtrip(vault):
    again = reopen(vault)
    assert plain(again.all_accounts()) == plain(ACCOUNTS)
    assert again.setting("autofill_delay") == 2 and again.setting("auto_lock") is True
    assert Vault(vault.path).get_pref("theme") == "light"  # đọc được khi chưa mở khóa
    assert os.listdir(vault.path.parent) == ["vault.db"]   # không sót file tạm


def test_nothing_readable_in_the_file(vault):
    """Điều kiện xong cập nhật 1: đọc nhị phân không thấy trường nào của tài khoản."""
    account = vault.accounts()[0]
    vault.save(replace(account, password="MatKhauMoi-55", note="GhiChuMoi"))
    vault.delete(vault.accounts(deleted=True)[0].id)
    vault.set_settings(hotkey="Ctrl+Alt+P")
    data = vault.path.read_bytes()
    secrets = [PASSWORD, "MatKhauMoi-55", "GhiChuMoi", "Ctrl+Alt+P", "is_favorite", "Bank"]
    for a in ACCOUNTS:
        secrets += [a.title, a.username, a.password, a.url, a.note]
    for text in filter(None, secrets):
        for encoding in ("utf-8", "utf-16-le"):
            assert text.encode(encoding) not in data
        assert json.dumps(text).strip('"').encode() not in data
    assert vault._data_key not in data


def test_wrong_password(vault):
    other = Vault(vault.path)
    with pytest.raises(WrongPassword):
        other.unlock(PASSWORD + "x")
    assert not other.is_open


def test_lock_forgets_everything(vault):
    vault.lock()
    state = repr(vars(vault))
    assert "BiMat-7f3a" not in state and vault._data_key is None
    for action in (vault.accounts, vault.all_accounts, vault.settings, vault.empty_trash,
                   lambda: vault.save(ACCOUNTS[0]), lambda: vault.setting("hotkey"),
                   lambda: vault.verify_password(PASSWORD), lambda: vault.add_many(ACCOUNTS)):
        with pytest.raises(VaultLocked):
            action()


def test_swapping_two_records_is_detected(vault):
    (id1, blob1), (id2, blob2) = rows(vault, "SELECT id, blob FROM records WHERE kind = 'account' LIMIT 2")
    rows(vault, "UPDATE records SET blob = ? WHERE id = ?", blob2, id1)
    rows(vault, "UPDATE records SET blob = ? WHERE id = ?", blob1, id2)
    again = reopen(vault)
    assert again.damaged == 2 and len(again.all_accounts()) == 1


def test_changing_kind_is_detected(vault):
    rows(vault, "UPDATE records SET kind = 'account' WHERE kind = 'settings'")
    assert reopen(vault).damaged == 1


def test_one_broken_record_does_not_block_the_rest_and_is_kept(vault):
    [(broken, _)] = rows(vault, "SELECT id, blob FROM records WHERE kind = 'account' LIMIT 1")
    rows(vault, "UPDATE records SET blob = x'00' WHERE id = ?", broken)
    again = reopen(vault)
    assert again.damaged == 1 and len(again.all_accounts()) == 2
    again.save(Account(title="Mới", password="x"))
    assert rows(vault, "SELECT COUNT(*) FROM records WHERE id = ?", broken) == [(1,)]


@pytest.mark.parametrize("name, value", [("memory_kib", 1), ("iterations", 10**9), ("lanes", 0)])
def test_tampered_kdf_is_refused(vault, name, value):
    rows(vault, "UPDATE meta SET value = ? WHERE key = 'kdf'", json.dumps({**crypto.KDF, name: value}).encode())
    with pytest.raises(VaultCorrupt):
        Vault(vault.path).unlock(PASSWORD)


@pytest.mark.parametrize("sql", ["UPDATE meta SET value = '9' WHERE key = 'format_version'",
                                 "DELETE FROM meta WHERE key = 'salt'", "DROP TABLE meta"])
def test_unreadable_vault_says_so(vault, sql):
    rows(vault, sql)
    with pytest.raises(VaultCorrupt):
        Vault(vault.path).unlock(PASSWORD)


def test_missing_file_is_not_created(tmp_path):
    vault = Vault(tmp_path / "khong-co.db")
    with pytest.raises(VaultCorrupt):
        vault.unlock(PASSWORD)
    assert not vault.exists() and vault.get_pref("theme", "dark") == "dark"


def test_create_never_overwrites(vault):
    before = vault.path.read_bytes()
    with pytest.raises(VaultError):
        Vault.create(vault.path, PASSWORD)
    assert vault.path.read_bytes() == before


def test_failed_create_leaves_nothing(tmp_path, monkeypatch):
    def broken(*args):
        raise OSError("ổ đĩa đầy")

    monkeypatch.setattr("app.vault.os.replace", broken)
    with pytest.raises(OSError):
        Vault.create(tmp_path / "moi" / "vault.db", PASSWORD, ACCOUNTS)
    assert os.listdir(tmp_path / "moi") == []


@pytest.mark.parametrize("password", ["", "x" * 11, " " * 12])
def test_weak_master_password_is_refused(tmp_path, vault, password):
    with pytest.raises(VaultError):
        Vault.create(tmp_path / "v.db", password)
    with pytest.raises(VaultError):
        vault.change_password(PASSWORD, password)
    assert reopen(vault).is_open


def test_change_password_keeps_records_and_uses_new_salt(vault):
    before = dict(rows(vault, "SELECT key, value FROM meta"))
    records = rows(vault, "SELECT * FROM records")
    with pytest.raises(WrongPassword):
        vault.change_password("sai mat khau roi", "mot cum tu gia khac")
    vault.change_password(PASSWORD, "mot cum tu gia khac")
    after = dict(rows(vault, "SELECT key, value FROM meta"))
    assert before["salt"] != after["salt"] and before["wrapped_key"] != after["wrapped_key"]
    assert records == rows(vault, "SELECT * FROM records")
    assert before["wrapped_key"] not in vault.path.read_bytes()
    with pytest.raises(WrongPassword):
        reopen(vault, PASSWORD)
    assert plain(reopen(vault, "mot cum tu gia khac").all_accounts()) == plain(ACCOUNTS)


def test_dates(vault):
    saved = vault.save(Account(title="Mới", password="một"))
    assert saved.created_at and saved.password_changed_at == saved.created_at
    old = replace(saved, password_changed_at="2020-01-01T00:00:00+00:00")
    vault.add_many([replace(old, id="")])  # thêm nguyên trạng thì giữ ngày cũ
    old = next(a for a in vault.accounts() if a.password_changed_at.startswith("2020"))
    assert vault.save(replace(old, note="x")).password_changed_at == old.password_changed_at
    assert vault.save(replace(old, password="hai")).password_changed_at != old.password_changed_at


def test_returned_accounts_are_copies(vault):
    vault.accounts()[0].title = "đổi ngoài kho"
    assert "đổi ngoài kho" not in [a.title for a in vault.accounts()]


def test_trash(vault):
    vault.set_deleted(vault.accounts()[0].id, True)
    assert len(vault.accounts(deleted=True)) == 2
    vault.empty_trash()
    assert len(reopen(vault).all_accounts()) == 1


def test_unknown_and_missing_fields_are_tolerated():
    account = Account.from_dict("x", {"title": "A", "truong_tuong_lai": 1})
    assert account == Account(id="x", title="A")


def test_file_can_be_replaced_while_vault_is_open(vault):
    """Kết nối phải được đóng sau mỗi lần dùng, nếu không Windows sẽ khóa file."""
    os.replace(vault.path, vault.path.with_name("doi-ten.db"))


def test_real_parameters_work(tmp_path, monkeypatch):
    monkeypatch.setattr(crypto, "KDF", REAL_KDF)
    vault = Vault.create(tmp_path / "that.db", "cụm từ có dấu đủ dài", ACCOUNTS)
    assert json.loads(rows(vault, "SELECT value FROM meta WHERE key = 'kdf'")[0][0]) == REAL_KDF
    assert len(reopen(vault, "cụm từ có dấu đủ dài").all_accounts()) == 3
