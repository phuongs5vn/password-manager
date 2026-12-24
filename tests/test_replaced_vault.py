"""File kho bị thay bằng kho khác trong lúc app đang khóa hoặc đang mở."""
import shutil
import sqlite3
from contextlib import closing

import pytest

from app.session import Session
from app.vault import Account, Vault, VaultCorrupt, VaultError, WrongPassword

from tests.conftest import PASSWORD, unlock

PIN = "482915"
OTHER_PASSWORD = "mat khau cua kho khac"


@pytest.fixture
def other(tmp_path):
    """Một kho khác hẳn, có tài khoản riêng."""
    return Vault.create(tmp_path / "khac" / "vault.db", OTHER_PASSWORD,
                        [Account(title="Của kho khác", password="x")]).path


@pytest.fixture
def session(qapp):
    session = Session()
    session.create(PASSWORD)
    session.vault.save(Account(title="Mẫu", password="gia"))
    session.set_pin(PASSWORD, PIN)
    yield session
    session.inactivity_timer.stop()


def test_pin_does_not_open_a_different_vault(session, other):
    session.lock()
    shutil.copyfile(other, session.vault.path)
    before = session.vault.path.read_bytes()
    with pytest.raises(VaultError, match="bị thay"):
        session.unlock_pin(PIN)
    assert not session.is_open and not session.pin_available and session._pin_box is None
    assert session.vault.path.read_bytes() == before
    with pytest.raises(WrongPassword):
        session.vault.unlock(PASSWORD)
    assert session.unlock_password(OTHER_PASSWORD)
    assert [a.title for a in session.vault.accounts()] == ["Của kho khác"]


def test_pin_still_works_when_the_same_vault_comes_back(session, tmp_path):
    """Chép đi chép lại đúng file đó thì vault_id không đổi."""
    session.lock()
    shutil.copyfile(session.vault.path, tmp_path / "ban-sao.db")
    shutil.copyfile(tmp_path / "ban-sao.db", session.vault.path)
    assert session.unlock_pin(PIN)


def test_login_screen_switches_to_the_master_password(controller, other, qtbot):
    unlock(controller)
    controller.session.set_pin(PASSWORD, PIN)
    controller.session.lock()
    shutil.copyfile(other, controller.session.vault.path)
    login = controller.login
    login.password_input.setText(PIN)
    login.process_auth()
    assert "bị thay" in login.notice.text()
    assert login.password_input.placeholderText() == "Mật khẩu chính"
    login.password_input.setText(OTHER_PASSWORD)
    login.process_auth()
    assert controller.window.vault_page.table.item(0, 1).text() == "Của kho khác"


@pytest.mark.parametrize("action", [
    lambda v: v.save(Account(title="Mới", password="x")),
    lambda v: v.set_deleted(v.accounts()[0].id, True),
    lambda v: v.delete(v.accounts()[0].id),
    lambda v: v.add_many([Account(title="Nhập", password="x")]),
    lambda v: v.set_settings(auto_lock=False),
    lambda v: v.change_password(PASSWORD, "mot cum tu gia khac"),
    lambda v: v.change_password(OTHER_PASSWORD, "mot cum tu gia khac"),
    lambda v: v.verify_password(PASSWORD),
], ids=["lưu", "vào thùng rác", "xóa hẳn", "nhập", "cài đặt", "đổi mật khẩu", "đổi bằng mật khẩu kho kia",
        "hỏi lại mật khẩu"])
def test_nothing_is_written_into_a_different_vault(session, other, action):
    shutil.copyfile(other, session.vault.path)
    before = session.vault.path.read_bytes()
    with pytest.raises(VaultError, match="bị thay"):
        action(session.vault)
    assert session.vault.path.read_bytes() == before
    assert [a.title for a in session.vault.accounts()] == ["Mẫu"]  # bộ nhớ cũng giữ nguyên


@pytest.mark.parametrize("length", [0, 4, 8, 15, 17, 32])
def test_salt_of_the_wrong_length_means_a_damaged_vault(session, length):
    session.lock()
    with closing(sqlite3.connect(session.vault.path)) as conn, conn:
        conn.execute("UPDATE meta SET value = ? WHERE key = 'salt'", (b"s" * length,))
    with pytest.raises(VaultCorrupt):
        Vault(session.vault.path).unlock(PASSWORD)
