"""Ghi kho bị lỗi thì phải nói rõ là chưa lưu, giữ hộp thoại mở và không đổi gì trong bộ nhớ."""
import os
import sqlite3
import stat
from contextlib import closing

import pytest
from PySide6.QtWidgets import QDialog, QFileDialog

from app import backup, legacy
from app.ui import dialogs
from app.ui.account_dialog import AccountDialog
from app.ui.password_form import ChangePasswordDialog
from app.ui.recycle_bin import RecycleBinDialog
from app.ui.settings_dialog import SettingsDialog
from app.vault import Account, Vault, VaultError

from tests.conftest import PASSWORD, SAMPLE


@pytest.fixture(params=["file chỉ đọc", "sqlite3.Error", "OSError"])
def broken_disk(request, dash, monkeypatch):
    """Trả về hàm làm hỏng việc ghi. Trường hợp đầu là lỗi thật của SQLite trên file chỉ đọc."""
    path = dash.vault.path

    def break_it():
        if request.param == "file chỉ đọc":
            os.chmod(path, stat.S_IREAD)
            return
        error = sqlite3.OperationalError("disk I/O error") if request.param == "sqlite3.Error" else OSError("đĩa")

        def fail(*args):
            raise error

        monkeypatch.setattr(Vault, "_connect", fail)

    yield break_it
    os.chmod(path, stat.S_IREAD | stat.S_IWRITE)


def shown(qtbot, dialog):
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog


def assert_reported(messages):
    [(title, text)] = messages
    assert "chưa" in (title + text).lower() and "lưu" in text
    assert SAMPLE.password not in text


@pytest.mark.parametrize("adding", [True, False], ids=["thêm", "sửa"])
def test_saving_an_account(dash, qtbot, messages, broken_disk, adding):
    before = dash.vault.all_accounts()
    dialog = shown(qtbot, AccountDialog(dash.vault, None, None if adding else before[0], dash))
    dialog.title_input.setText("Tên mới")
    dialog.password_input.setText(SAMPLE.password)
    broken_disk()
    dialog.btn_save.click()
    assert_reported(messages)
    assert dialog.isVisible() and dialog.title_input.text() == "Tên mới"  # chữ đã gõ vẫn còn
    assert dash.vault.all_accounts() == before


def test_deleting_an_account(dash, messages, broken_disk):
    broken_disk()
    dash.btn_delete.click()
    del messages[0]  # câu hỏi xác nhận
    assert_reported(messages)
    assert len(dash.vault.accounts()) == 1 and dash.table.rowCount() == 1


@pytest.mark.parametrize("button, questions", [("btn_restore", 0), ("btn_delete", 1), ("btn_empty", 1)])
def test_recycle_bin(dash, qtbot, messages, broken_disk, button, questions):
    dash.vault.set_deleted(dash.selected_id(), True)
    dialog = shown(qtbot, RecycleBinDialog(dash.vault, dash))
    dialog.table.setCurrentCell(0, 1)
    broken_disk()
    getattr(dialog, button).click()
    del messages[:questions]
    assert_reported(messages)
    assert dialog.isVisible() and dialog.table.rowCount() == 1
    assert len(dash.vault.accounts(deleted=True)) == 1


def test_saving_settings(controller, dash, qtbot, messages, broken_disk):
    dialog = shown(qtbot, SettingsDialog(controller.session, parent=dash))
    dialog.auto_lock_cb.setChecked(False)
    dialog.theme_combo.setCurrentIndex(1)
    broken_disk()
    dialog.btn_save.click()
    assert_reported(messages)
    assert dialog.isVisible() and not dialog.auto_lock_cb.isChecked()
    assert dash.vault.setting("auto_lock") is True and controller.session.inactivity_timer.isActive()


def test_settings_and_theme_are_saved_together_or_not_at_all(controller, dash, qtbot, messages):
    with closing(sqlite3.connect(dash.vault.path)) as conn, conn:
        conn.execute("CREATE TRIGGER t BEFORE INSERT ON prefs BEGIN SELECT RAISE(ABORT, 'hong'); END")
    dialog = shown(qtbot, SettingsDialog(controller.session, parent=dash))
    dialog.auto_lock_cb.setChecked(False)
    dialog.theme_combo.setCurrentIndex(1)
    dialog.btn_save.click()
    assert_reported(messages)
    again = Vault(dash.vault.path)
    again.unlock(PASSWORD)
    assert again.setting("auto_lock") is True and again.get_pref("theme", "dark") == "dark"


def test_pin_and_master_password(controller, dash, qtbot, messages, broken_disk):
    settings = shown(qtbot, SettingsDialog(controller.session, parent=dash))
    change = shown(qtbot, ChangePasswordDialog(dash.vault, settings))
    change.current.setText(PASSWORD)
    for field in (change.form.first, change.form.second):
        field.setText("mot cum tu gia khac")
    change.form.understood.setChecked(True)
    broken_disk()
    change.btn_save.click()
    assert len(messages) == 1 and change.isVisible() and change.result() != QDialog.Accepted
    messages.clear()
    messages.secrets = [PASSWORD, "482915", "482915"]
    settings.set_pin()
    assert len(messages) == 1 and "chưa" in messages[0][0].lower() + messages[0][1].lower()
    assert not controller.session.has_pin


def test_restoring_a_backup_writes_accounts_and_settings_together(tmp_path, monkeypatch):
    """Nếu báo chưa lưu thì đúng là chưa có gì được lưu, kể cả khi lỗi ở phần cài đặt."""
    empty = Vault.create(tmp_path / "k" / "vault.db", PASSWORD)
    original = Vault._seal_record

    def fail_on_settings(data_key, vault_id, kind, *rest):
        if kind == "settings":
            raise sqlite3.OperationalError("disk full")
        return original(data_key, vault_id, kind, *rest)

    monkeypatch.setattr(Vault, "_seal_record", staticmethod(fail_on_settings))
    with pytest.raises(VaultError):
        backup.apply_import(empty, backup.Imported([Account(title="A", password="x")], {"autofill_delay": 1}), False)
    again = Vault(empty.path)
    again.unlock(PASSWORD)
    assert again.all_accounts() == [] == empty.all_accounts()


def test_disk_error_while_creating_a_vault(controller, messages, monkeypatch):
    def full(*args):
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(Vault, "_write_new", full)
    form = controller.login.form
    form.first.setText(PASSWORD)
    form.second.setText(PASSWORD)
    form.understood.setChecked(True)
    controller.login.create()
    assert len(messages) == 1 and controller.login.isVisible()
    assert not controller.session.vault.exists()


def test_a_finished_backup_is_not_reported_as_failed(controller, dash, qtbot, messages, monkeypatch, tmp_path):
    """File sao lưu đã ghi xong, chỉ có ngày sao lưu là không vào được kho."""
    path = tmp_path / "luu.pmbackup"
    settings = shown(qtbot, SettingsDialog(controller.session, parent=dash))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(path), ""))

    def fill(dialog):
        dialog.form.first.setText("mat khau sao luu gia")
        return True

    monkeypatch.setattr(dialogs, "run", fill)
    messages.secrets = [PASSWORD]
    os.chmod(dash.vault.path, stat.S_IREAD)
    try:
        settings.data_tab.btn_backup.click()
    finally:
        os.chmod(dash.vault.path, stat.S_IREAD | stat.S_IWRITE)
    [(title, text)] = messages
    assert title == "Đã sao lưu" and "chưa ghi được ngày sao lưu" in text
    assert len(backup.read_file(path, "mat khau sao luu gia").accounts) == 1


def test_a_deleted_old_file_is_not_reported_as_kept(tmp_path):
    old = tmp_path / "cu.db"
    old.write_bytes(b"kho cu gia")
    vault = Vault.create(tmp_path / "k" / "vault.db", PASSWORD, settings={
        "last_backup_at": "2026-01-01", "legacy_file": {"path": str(old), "sha256": legacy.fingerprint(old)}})
    os.chmod(vault.path, stat.S_IREAD)
    try:
        legacy.delete_old_file(vault)
    finally:
        os.chmod(vault.path, stat.S_IREAD | stat.S_IWRITE)
    assert not old.exists() and legacy.old_file(vault) is None
