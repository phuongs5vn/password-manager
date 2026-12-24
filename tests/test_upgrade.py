"""Mở kho của bản 1.1. File mẫu do chính code của tag v1.1 tạo ra, chỉ có dữ liệu giả."""
import json
import shutil
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from app import backup
from app import vault as vault_module
from app.vault import Account, Vault, VaultError, WrongPassword
from tests.conftest import PASSWORD, unlock

DUMP = Path(__file__).parent / "data" / "kho-1.1.sql"
SETTINGS = {"autofill_delay": 1, "hotkey": "Ctrl+Alt+P", "last_backup_at": "2026-03-01T00:00:00+00:00"}
ACCOUNTS = [
    Account(id="11111111-1111-4111-8111-111111111111", title="Gmail mẫu", username="an@example.com",
            password="Giả-1!", url="https://mail.example", note="hai\ndòng", category="Email", is_favorite=True,
            created_at="2026-01-02T03:04:05+00:00", password_changed_at="2026-02-03T04:05:06+00:00"),
    Account(id="22222222-2222-4222-8222-222222222222", title="Đã xóa", username="cu", password="mật khẩu 🔑",
            category="Danh mục lạ", is_deleted=True),
]


def make_old(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(DUMP.read_text(encoding="utf-8"))
    return path


@pytest.fixture
def old(tmp_path):
    return make_old(tmp_path / "vault.db")


def version(path):
    with closing(sqlite3.connect(path)) as conn:
        return bytes(conn.execute("SELECT value FROM meta WHERE key = 'format_version'").fetchone()[0])


def copies(path):
    return sorted(p for p in path.parent.iterdir() if p.name.startswith(path.stem) and p != path)


def test_everything_survives_and_new_fields_get_defaults(old):
    before = old.read_bytes()
    vault = Vault(old)
    vault.unlock(PASSWORD)
    assert vault.all_accounts() == ACCOUNTS and vault.damaged == 0
    assert {k: v for k, v in vault.settings().items() if k != "upgrade_copy"} == SETTINGS
    assert vault.get_pref("theme") == "light" and version(old) == b"3"

    [copy] = copies(old)
    assert vault.upgraded_copy == copy == Path(vault.setting("upgrade_copy"))
    assert copy.read_bytes() == before  # bản 1.1 vẫn mở được bản sao này


def test_second_opening_makes_no_more_copies(old):
    for _ in range(2):
        vault = Vault(old)
        vault.unlock(PASSWORD)
    assert vault.upgraded_copy is None and len(copies(old)) == 1
    assert vault.all_accounts() == ACCOUNTS


def test_wrong_password_changes_nothing(old):
    before = old.read_bytes()
    with pytest.raises(WrongPassword):
        Vault(old).unlock(PASSWORD + "x")
    assert old.read_bytes() == before and copies(old) == []


@pytest.mark.parametrize("broken", ["write", "verify"])
def test_no_upgrade_without_a_good_copy(old, monkeypatch, broken):
    before = old.read_bytes()

    def full_disk(*args):
        raise OSError(28, "No space left on device")

    if broken == "write":
        monkeypatch.setattr(vault_module.os, "fsync", full_disk)
    else:
        real = Path.read_bytes
        monkeypatch.setattr(Path, "read_bytes", lambda p: real(p)[:-1] if p.suffix == ".tmp" else real(p))
    vault = Vault(old)
    with pytest.raises(VaultError, match="chưa cất được bản sao"):
        vault.unlock(PASSWORD)
    assert not vault.is_open and old.read_bytes() == before and copies(old) == []


def test_failed_write_keeps_the_old_format(old):
    """File đang bị chương trình khác giữ thì để yên."""
    before = old.read_bytes()
    with closing(sqlite3.connect(old)) as other:
        other.execute("BEGIN IMMEDIATE")
        vault = Vault(old)
        with pytest.raises(VaultError):
            vault.unlock(PASSWORD)
    assert old.read_bytes() == before and not vault.is_open


def test_an_existing_file_is_never_overwritten(old):
    taken = old.with_name("vault-truoc-ban-2.db")
    taken.write_bytes(b"file cua nguoi dung")
    vault = Vault(old)
    vault.unlock(PASSWORD)
    assert taken.read_bytes() == b"file cua nguoi dung"
    assert vault.upgraded_copy.name == "vault-truoc-ban-2-2.db"


def test_old_file_put_back_while_locked_is_upgraded_through_the_pin(controller, qtbot):
    path = make_old(controller.session.vault.path)
    controller.login.close()
    controller._show_login()
    page = unlock(controller)
    assert "định dạng mới" in controller.window.status.text()
    [copy] = copies(path)
    controller.session.set_pin(PASSWORD, "482915")
    controller.session.lock()
    shutil.copyfile(copy, path)
    controller.login.password_input.setText("482915")
    controller.login.process_auth()
    assert version(path) == b"3" and len(copies(path)) == 1
    assert controller.window.vault_page is not page and controller.session.vault.all_accounts() == ACCOUNTS


def test_unknown_format_is_refused(old):
    with closing(sqlite3.connect(old)) as conn, conn:
        conn.execute("UPDATE meta SET value = ? WHERE key = 'format_version'", (b"4",))
    with pytest.raises(VaultError, match="phiên bản khác"):
        Vault(old).unlock(PASSWORD)
    assert copies(old) == []


@pytest.mark.parametrize("name, password, expected", [("sao-luu-1.1.txt", "mật khẩu sao lưu giả", ACCOUNTS),
                                                      ("xuat-1.1.txt", None, ACCOUNTS[:1])])
def test_backup_and_json_of_the_old_version_still_open(name, password, expected):
    imported = backup.read_file(DUMP.with_name(name), password)
    assert [replace(a, id="") for a in imported.accounts] == [replace(a, id="") for a in expected]


def test_new_fields_go_through_backup_and_json(old, tmp_path):
    account = Account(id="moi", title="Mới", password="x", extra_urls=("https://a.example", "b.example"),
                      fill_sequence="{PASSWORD}", programs=("game.exe",))
    vault = Vault(old)
    vault.unlock(PASSWORD)
    vault.add_many([account])
    backup.write_backup(vault, tmp_path / "luu.pmbackup", "mật khẩu sao lưu giả")
    assert account in backup.read_file(tmp_path / "luu.pmbackup", "mật khẩu sao lưu giả").accounts
    backup.export_json(vault, tmp_path / "xuat.json")
    assert replace(account, id="") in backup.read_file(tmp_path / "xuat.json").accounts


@pytest.mark.parametrize("field, value", [("extra_urls", "https://a.example"), ("programs", [1]), ("extra_urls", {"a": 1})])
def test_broken_lists_are_refused(tmp_path, field, value):
    path = tmp_path / "hong.json"
    path.write_text(json.dumps([{"title": "a", "password": "b", field: value}]), encoding="utf-8")
    with pytest.raises(VaultError, match=field):
        backup.read_file(path)


def test_settings_say_where_the_copy_is(controller, qtbot):
    path = make_old(controller.session.vault.path)
    controller.login.close()
    controller._show_login()
    unlock(controller)
    note = controller.window.settings_page.data_tab.copy_note
    assert copies(path)[0].name in note.text() and not note.isHidden()
