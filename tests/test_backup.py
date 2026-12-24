import json
import os
from dataclasses import replace

import pytest
from PySide6.QtWidgets import QFileDialog

from app import backup, crypto
from app.backup import BackupError, NeedPassword
from app.ui import dialogs
from app.ui.settings_page import SettingsPage
from app.vault import Account, Vault, VaultError

from tests.conftest import PASSWORD
from tests.test_vault import ACCOUNTS, plain

SECRET = "mật khẩu sao lưu giả"


@pytest.fixture
def vault(tmp_path):
    return Vault.create(tmp_path / "a" / "vault.db", PASSWORD, ACCOUNTS,
                        {"autofill_delay": 1, "auto_lock": False, "pin": {"key": "bí mật của PIN"},
                         "last_backup_at": "x"})


@pytest.fixture
def empty(tmp_path):
    return Vault.create(tmp_path / "b" / "vault.db", PASSWORD)


@pytest.fixture
def saved(vault, tmp_path):
    path = tmp_path / "luu.pmbackup"
    assert backup.write_backup(vault, path, SECRET).accounts == 3
    return path


def test_restore_to_empty_vault_brings_everything_back(vault, empty, saved):
    imported = backup.read_file(saved, SECRET)
    assert backup.apply_import(empty, imported, False) == 3
    again = Vault(empty.path)
    again.unlock(PASSWORD)
    assert again.all_accounts() == vault.all_accounts()  # đủ mọi trường, kể cả id và thùng rác
    assert again.setting("autofill_delay") == 1 and again.setting("auto_lock") is False
    assert again.setting("pin") is None  # PIN không đi theo bản sao lưu


def test_backup_file_is_unreadable_and_has_the_agreed_shape(saved):
    text = saved.read_text(encoding="utf-8")
    for account in ACCOUNTS:
        for value in filter(None, (account.title, account.username, account.password, account.url, account.note)):
            assert value not in text and json.dumps(value).strip('"') not in text
    content = json.loads(text)
    assert set(content) == {"format", "version", "kdf", "salt", "data"}
    assert not list(saved.parent.glob("*.tmp"))


def test_backup_password_rules(vault, saved, tmp_path):
    with pytest.raises(NeedPassword):
        backup.read_file(saved)
    with pytest.raises(BackupError, match="Sai mật khẩu"):
        backup.read_file(saved, SECRET + "x")
    with pytest.raises(BackupError, match="12"):
        backup.write_backup(vault, tmp_path / "yeu.pmbackup", "ngắn")
    assert not (tmp_path / "yeu.pmbackup").exists()


@pytest.mark.parametrize("change", [
    {"data": "AAAA"}, {"data": "không phải base64"}, {"salt": None}, {"kdf": {"memory_kib": 1}},
    {"kdf": {**crypto.KDF, "iterations": 10**9}}, {"version": 99}, {"format": "khác"}])
def test_damaged_backup(saved, change):
    saved.write_text(json.dumps({**json.loads(saved.read_text(encoding="utf-8")), **change}), encoding="utf-8")
    with pytest.raises(BackupError):
        backup.read_file(saved, SECRET)


def test_json_export_has_every_field(vault, empty, tmp_path):
    path = tmp_path / "xuat.json"
    assert backup.export_json(vault, path) == 2
    items = json.loads(path.read_text(encoding="utf-8"))["accounts"]
    assert set(items[0]) == {"id", *Account().to_dict()}
    assert items[0]["url"] == "https://mau.example" and items[0]["is_favorite"] is True
    backup.apply_import(empty, backup.read_file(path), False)
    assert plain(empty.accounts()) == plain(vault.accounts())


def test_old_json_with_five_fields(empty, tmp_path):
    path = tmp_path / "cu.json"
    path.write_text(json.dumps([{"title": "A", "username": None, "password": "gia", "category": "Game",
                                 "note": "có dấu"}]), encoding="utf-8")
    backup.apply_import(empty, backup.read_file(path), False)
    [account] = empty.accounts()
    assert replace(account, id="") == Account(title="A", password="gia", category="Game", note="có dấu")


@pytest.mark.parametrize("content", [
    "không phải json", "{}", "3", '[{"title": "thiếu mật khẩu"}]', '[{"password": 1}]', "[1]",
    '[{"password": "BiMatGia"}, {"password": "x", "title": 5}]', '[{"password": "x", "is_favorite": "có"}]',
    '{"format": "password-manager-json", "version": 1}'])
def test_bad_file_changes_nothing_and_leaks_nothing(tmp_path, content):
    path = tmp_path / "hong.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(BackupError) as error:
        backup.read_file(path)
    assert "BiMatGia" not in str(error.value)


def test_import_is_all_or_nothing(vault, empty, saved, monkeypatch):
    imported = backup.read_file(saved, SECRET)
    original, calls = Vault._seal_record, []

    def fail_on_third(*args):
        calls.append(1)
        if len(calls) == 3:
            raise OSError("lỗi giữa chừng")
        return original(*args)

    monkeypatch.setattr(Vault, "_seal_record", staticmethod(fail_on_third))
    with pytest.raises(VaultError):
        backup.apply_import(empty, imported, False)
    again = Vault(empty.path)
    again.unlock(PASSWORD)
    assert again.all_accounts() == [] == empty.all_accounts()


def test_duplicates(vault, saved):
    changed = replace(vault.accounts()[0], password="mới hơn")
    vault.save(changed)
    imported = backup.read_file(saved, SECRET)
    assert backup.count_duplicates(vault, imported.accounts) == (3, 1)
    assert backup.apply_import(vault, imported, keep_duplicates=False) == 0
    assert vault.get(changed.id).password == "mới hơn"  # không ghi đè
    assert backup.apply_import(vault, imported, keep_duplicates=True) == 3
    assert len(vault.all_accounts()) == 6
    assert vault.get(changed.id).password == "mới hơn"


def test_same_name_but_other_username_is_not_a_duplicate(vault):
    other = replace(ACCOUNTS[0], username="nguoi.khac")
    assert backup.count_duplicates(vault, [other]) == (0, 0)


def test_settings_are_restored_only_into_an_empty_vault(vault, empty, saved):
    empty.save(Account(title="Có sẵn", password="x"))
    backup.apply_import(empty, backup.read_file(saved, SECRET), False)
    assert empty.setting("autofill_delay") == 3


def test_vault_file_cannot_be_chosen_as_destination(vault):
    before = vault.path.read_bytes()
    with pytest.raises(BackupError):
        backup.export_json(vault, vault.path)
    assert vault.path.read_bytes() == before


def test_failed_backup_keeps_the_previous_one(vault, saved, monkeypatch):
    before = saved.read_bytes()
    monkeypatch.setattr(backup, "read_file", lambda *a: None)  # giả sử đọc lại thấy sai
    with pytest.raises(BackupError, match="không khớp"):
        backup.write_backup(vault, saved, SECRET)
    assert saved.read_bytes() == before and not list(saved.parent.glob("*.tmp"))


@pytest.mark.parametrize("write", [lambda v, p: backup.write_backup(v, p, SECRET), backup.export_json],
                         ids=["sao lưu", "json"])
def test_file_is_flushed_to_disk_before_it_replaces_the_old_one(vault, tmp_path, monkeypatch, write):
    path = tmp_path / "luu.pmbackup"
    path.write_text("bản cũ", encoding="utf-8")
    steps = []

    def fsync(handle):
        # Lúc này file tạm phải có đủ nội dung, không còn phần nào nằm trong bộ đệm của Python
        content = path.with_name(path.name + ".tmp").read_text(encoding="utf-8")
        assert json.loads(content)["version"] == backup.VERSION
        steps.append("fsync")
        real_fsync(handle)

    def replace_file(source, target):
        steps.append("replace")
        real_replace(source, target)

    real_fsync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(os, "replace", replace_file)
    write(vault, path)
    assert steps == ["fsync", "replace"]


# --------------------------------------------- mục trùng nhưng khác mật khẩu, ghi chú

@pytest.mark.parametrize("changes, expected", [
    ([{}, {}], "đều giống"),
    ([{"password": "khác"}, {}], "1 mục có mật khẩu hoặc ghi chú khác"),
    ([{"password": "khác"}, {"note": "khác"}], "2 mục có mật khẩu hoặc ghi chú khác"),
    ([{"category": "Game", "is_favorite": False}, {}], "đều giống"),
])
def test_import_says_how_many_duplicates_differ(controller, dash, qtbot, monkeypatch, messages, tmp_path,
                                                changes, expected):
    dash.vault.save(Account(title="GitHub", username="an", password="gia", note="cũ"))
    path = tmp_path / "nhap.json"
    accounts = sorted(dash.vault.accounts(), key=lambda a: a.title)
    path.write_text(json.dumps([{**a.to_dict(), **change} for a, change in zip(accounts, changes)]),
                    encoding="utf-8")
    settings = SettingsPage(controller.session)
    qtbot.addWidget(settings)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    asked = []
    monkeypatch.setattr(dialogs, "choose", lambda parent, title, text, options: asked.append(text))
    settings.data_tab.btn_import.click()
    assert expected in asked[0]
    assert len(dash.vault.accounts()) == 2


def test_a_copy_equal_to_any_existing_one_does_not_count_as_different(controller, dash, qtbot, monkeypatch,
                                                                      tmp_path):
    """Kho có hai mục cùng tên với mật khẩu khác nhau: nhập lại đúng một trong hai thì không mất gì."""
    [account] = dash.vault.accounts()
    dash.vault.save(replace(account, id="", password="bản thứ hai"))
    path = tmp_path / "nhap.json"
    path.write_text(json.dumps([account.to_dict()]), encoding="utf-8")
    settings = SettingsPage(controller.session)
    qtbot.addWidget(settings)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    asked = []
    monkeypatch.setattr(dialogs, "choose", lambda parent, title, text, options: asked.append(text))
    settings.data_tab.btn_import.click()
    assert "đều giống" in asked[0]
