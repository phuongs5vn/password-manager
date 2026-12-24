import sqlite3
from contextlib import closing

import pytest

from app.session import Session
from app.vault import Account, Vault, VaultError, WrongPassword

from tests.conftest import PASSWORD

PIN = "482915"


@pytest.fixture
def session(qapp):
    session = Session()
    session.create(PASSWORD)
    session.vault.save(Account(title="Mẫu", password="gia"))
    yield session
    session.inactivity_timer.stop()


@pytest.fixture
def with_pin(session):
    session.set_pin(PASSWORD, PIN)
    return session


def test_pin_reopens_after_lock(with_pin):
    with_pin.lock()
    assert not with_pin.is_open and with_pin.pin_available
    assert with_pin.unlock_pin(PIN)
    assert [a.title for a in with_pin.vault.accounts()] == ["Mẫu"]
    assert not with_pin.pin_available  # đang mở thì không giữ gì về PIN


def test_no_pin_means_master_only(session):
    session.lock()
    assert not session.pin_available and not session.unlock_pin(PIN)
    assert session.unlock_password(PASSWORD)


def test_five_wrong_pins_drop_everything(with_pin):
    with_pin.lock()
    for left in (4, 3, 2, 1, 0):
        assert not with_pin.unlock_pin("000000")
        assert with_pin.pin_attempts_left == left
    assert not with_pin.pin_available and with_pin._pin_box is None
    assert not with_pin.unlock_pin(PIN)
    assert with_pin.unlock_password(PASSWORD)


def test_correct_pin_resets_the_counter(with_pin):
    for _ in range(3):
        with_pin.lock()
        for _ in range(4):
            assert not with_pin.unlock_pin("000000")
        assert with_pin.unlock_pin(PIN)


def test_new_run_always_needs_the_master_password(with_pin):
    """Mở lại app không cho thử PIN, nên không còn mẹo mở lại app để được thử thêm 5 lần."""
    with_pin.lock()
    new_run = Session(Vault(with_pin.vault.path))
    assert not new_run.pin_available and not new_run.unlock_pin(PIN)
    assert new_run.unlock_password(PASSWORD)
    new_run.inactivity_timer.stop()


def test_nothing_about_the_pin_is_readable_on_disk(with_pin):
    with closing(sqlite3.connect(with_pin.vault.path)) as conn:
        assert {k for k, in conn.execute("SELECT key FROM meta")} == {
            "format_version", "vault_id", "kdf", "salt", "wrapped_key"}
        assert conn.execute("SELECT * FROM prefs").fetchall() == []
    data = with_pin.vault.path.read_bytes()
    stored = with_pin.vault.setting("pin")
    for text in (PIN, stored["key"], stored["salt"], '"pin"'):
        assert text.encode() not in data


def test_locked_memory_has_no_plain_keys(with_pin):
    data_key = with_pin.vault._data_key
    pin_key = with_pin.vault.setting("pin")["key"]
    with_pin.lock()
    held = repr(vars(with_pin)) + repr(vars(with_pin.vault))
    assert repr(data_key)[2:-1] not in held and pin_key not in held


def test_setting_and_removing_pin_needs_the_master_password(session):
    with pytest.raises(WrongPassword):
        session.set_pin("sai mat khau roi", PIN)
    assert not session.has_pin
    session.set_pin(PASSWORD, PIN)
    with pytest.raises(WrongPassword):
        session.remove_pin("sai mat khau roi")
    assert session.has_pin
    session.remove_pin(PASSWORD)
    session.lock()
    assert not session.pin_available


@pytest.mark.parametrize("pin", ["12345", "12345a", "", "１２３４５６", "²²²²²²"])
def test_bad_pin(session, pin):
    with pytest.raises(VaultError):
        session.set_pin(PASSWORD, pin)


def test_pin_survives_master_password_change(with_pin):
    with_pin.vault.change_password(PASSWORD, "mot cum tu gia khac")
    with_pin.lock()
    assert with_pin.unlock_pin(PIN)


def test_broken_pin_data_does_not_prevent_locking(with_pin):
    with_pin.vault._settings["pin"] = {"key": "hỏng"}
    locked = []
    with_pin.locked.connect(lambda: locked.append(True))
    with_pin.lock()
    assert locked and not with_pin.is_open and not with_pin.pin_available
