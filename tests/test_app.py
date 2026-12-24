"""Thử cả app qua giao diện, với bàn phím, phím tắt và clipboard giả."""
import sqlite3
from contextlib import closing

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog

from app import paths
from app.crypto import CryptoManager
from app.ui import dashboard as dashboard_module
from app.ui import dialogs
from app.ui.account_dialog import AccountDialog
from app.ui.recycle_bin import RecycleBinDialog
from app.ui.settings_dialog import SettingsDialog
from app.vault import Account, init_db

from tests.conftest import PASSWORD

SAMPLE = Account(title="Facebook", username="an@example.com", password="Giả-1!", url="https://facebook.com",
                 note="ghi chú có dấu", category="Bank", is_favorite=True)
REAL_ASK = dialogs.ask
OLD_SCHEMA = ("CREATE TABLE accounts (id INTEGER PRIMARY KEY, title TEXT, username TEXT, password TEXT, "
              "note TEXT, category TEXT, is_favorite INTEGER DEFAULT 0, url TEXT, is_deleted INTEGER DEFAULT 0)")


@pytest.fixture(autouse=True)
def database(isolated):
    init_db()


def unlock(controller):
    controller.login.password_input.setText(PASSWORD)
    controller.login.process_auth()
    return controller.dashboard


@pytest.fixture
def dash(controller):
    dashboard = unlock(controller)
    dashboard.vault.save(SAMPLE)
    dashboard.load_data()
    dashboard.table.setCurrentCell(0, 1)
    return dashboard


def titles(dashboard):
    return [dashboard.table.item(row, 1).text() for row in range(dashboard.table.rowCount())]


def edit(monkeypatch, dashboard, change):
    def fake_exec(dialog):
        change(dialog)
        dialog.save_data()
        return dialog.result()

    monkeypatch.setattr(AccountDialog, "exec", fake_exec)
    dashboard.edit_account()


# ------------------------------------------------------------------- tài khoản

@pytest.mark.parametrize("schema", [None, OLD_SCHEMA], ids=["kho mới", "kho cũ, url ở cuối"])
def test_editing_one_field_keeps_the_rest(controller, monkeypatch, schema):
    if schema:
        with closing(sqlite3.connect(paths.DB_PATH)) as conn, conn:
            conn.execute("DROP TABLE accounts")
            conn.execute(schema)
    dashboard = unlock(controller)
    dashboard.vault.save(SAMPLE)
    dashboard.load_data()
    dashboard.table.setCurrentCell(0, 1)
    edit(monkeypatch, dashboard, lambda dialog: dialog.title_input.setText("Tên mới"))
    [saved] = dashboard.vault.accounts()
    assert saved == Account(**{**vars(SAMPLE), "id": saved.id, "title": "Tên mới"})


@pytest.mark.parametrize("field, value", [("category", "Danh mục lạ"), ("category", ""), ("note", "hai\ndòng")])
def test_editing_keeps_unusual_values(dash, monkeypatch, field, value):
    account = dash.vault.accounts()[0]
    setattr(account, field, value)
    dash.vault.save(account)
    edit(monkeypatch, dash, lambda dialog: dialog.fav_checkbox.setChecked(False))
    assert getattr(dash.vault.accounts()[0], field) == value


def test_search_delete_restore(dash, qtbot):
    dash.vault.save(Account(title="GitHub", username="an", password="x"))
    dash.load_data()
    assert titles(dash) == ["Facebook", "GitHub"]  # yêu thích đứng trước
    dash.search_bar.setText("GIT")
    dash.table.setCurrentCell(0, 1)
    dash.delete_account()
    dash.search_bar.setText("")
    assert titles(dash) == ["Facebook"]

    trash = RecycleBinDialog(dash.vault)
    qtbot.addWidget(trash)
    trash.table.setCurrentCell(0, 1)
    trash.restore_account()
    dash.load_data()
    assert titles(dash) == ["Facebook", "GitHub"]


# ------------------------------------------------------------- khóa và phím tắt

def test_hotkey_does_nothing_when_locked(controller, dash, desktop, qtbot):
    controller.session.lock()
    assert controller.hotkey._api.active == []
    controller.hotkey.pressed.emit()  # kể cả khi thông điệp đã nằm sẵn trong hàng đợi
    qtbot.wait(60)
    assert desktop.keys == []


def test_hotkey_types_once_after_three_locks(controller, dash, desktop, qtbot):
    for _ in range(3):
        controller.session.lock()
        dashboard = unlock(controller)
    assert len(controller.hotkey._api.active) == 1
    dashboard.table.setCurrentCell(0, 1)
    with qtbot.waitSignal(controller.autofill.finished, timeout=3000):
        controller.hotkey.pressed.emit()
    qtbot.wait(60)
    assert "".join(desktop.keys) == SAMPLE.username + "<tab>" + SAMPLE.password


def test_locking_cancels_countdown_and_says_so(controller, dash, desktop, qtbot):
    dash.toggle_autofill()
    controller.session.lock()
    qtbot.wait(60)
    assert desktop.keys == [] and "app đã khóa" in controller.login.notice.text()


def test_locking_while_typing(controller, dash, desktop, qtbot):
    import time
    desktop.on_sleep = lambda: time.sleep(0.005)
    dash.toggle_autofill()
    qtbot.waitUntil(lambda: len(desktop.keys) > 2)
    controller.session.lock()
    count = len(desktop.keys)
    qtbot.waitUntil(lambda: "app đã khóa" in controller.login.notice.text())
    assert len(desktop.keys) == count


def test_locking_closes_nested_dialogs_and_wipes_the_table(controller, dash, monkeypatch):
    seen = []

    def lock_now():
        seen.extend(w for w in QApplication.topLevelWidgets() if isinstance(w, QDialog) and w.isVisible())
        controller.session.lock()

    QTimer.singleShot(50, lambda: AccountDialog(dash.vault, SAMPLE, dash).exec())
    QTimer.singleShot(150, lock_now)
    dash.edit_account()  # chỉ trả về khi mọi hộp thoại đã đóng
    assert len(seen) == 2
    assert dash.table.rowCount() == 0
    assert controller.dashboard is None and controller.login.isVisible()


def test_message_box_closed_by_lock_counts_as_no(controller, dash, monkeypatch):
    monkeypatch.setattr(dialogs, "ask", REAL_ASK)
    QTimer.singleShot(50, controller.session.lock)
    dash.delete_account()
    unlock(controller)
    assert titles(controller.dashboard) == ["Facebook"]


def test_busy_hotkey_is_reported(controller, desktop):
    controller.hotkey._api.taken.add((0x6, 0x41))
    dashboard = unlock(controller)
    assert "Ctrl+Shift+A" in dashboard.status.text()


# ------------------------------------------------------------------- cài đặt

def open_settings(monkeypatch, dashboard, change):
    def fake_exec(dialog):
        change(dialog)
        dialog.save_settings()
        return dialog.result()

    monkeypatch.setattr(SettingsDialog, "exec", fake_exec)
    dashboard.open_settings()


def test_auto_lock_is_three_minutes_and_applies_at_once(controller, dash, monkeypatch):
    timer = controller.session.inactivity_timer
    assert timer.interval() == 180_000 and timer.isActive()
    open_settings(monkeypatch, dash, lambda d: d.auto_lock_cb.setChecked(False))
    assert not timer.isActive()
    open_settings(monkeypatch, dash, lambda d: d.auto_lock_cb.setChecked(True))
    assert timer.isActive()


def test_auto_lock_fires(controller, dash, qtbot):
    controller.session.inactivity_timer.setInterval(20)
    qtbot.waitUntil(lambda: not controller.session.is_open)
    assert controller.login.isVisible()


def test_delay_shows_on_the_button(dash, monkeypatch):
    assert dash.btn_autofill.text() == "Tự điền (3 giây)"
    for index, seconds in enumerate((1, 2, 3)):
        open_settings(monkeypatch, dash, lambda d: d.delay_combo.setCurrentIndex(index))
        assert dash.btn_autofill.text() == f"Tự điền ({seconds} giây)"


def test_pressing_the_button_again_cancels(controller, dash, desktop, qtbot):
    dash.toggle_autofill()
    assert dash.btn_autofill.text() == "Hủy tự điền (3)"
    dash.toggle_autofill()
    qtbot.wait(60)
    assert desktop.keys == [] and dash.btn_autofill.text() == "Tự điền (3 giây)"


def test_changing_hotkey(controller, dash, monkeypatch, messages):
    open_settings(monkeypatch, dash, lambda d: d.hotkey_input.setKeySequence(QKeySequence("Ctrl+Alt+P")))
    assert controller.hotkey._api.active == [(0x3, 0x50)]
    controller.hotkey._api.taken.add((0x3, 0x51))
    open_settings(monkeypatch, dash, lambda d: d.hotkey_input.setKeySequence(QKeySequence("Ctrl+Alt+Q")))
    assert "Ctrl+Alt+Q" in messages[-1][1]
    assert controller.hotkey._api.active == [(0x3, 0x50)]


# ------------------------------------------------------------- clipboard, file

def test_copy_password(dash, clip):
    dash.copy_password()
    assert clip.text == SAMPLE.password
    dash.copy_username()
    assert clip.text == SAMPLE.username


def test_open_website_adds_scheme(dash, monkeypatch):
    opened = []
    monkeypatch.setattr(dashboard_module.webbrowser, "open", opened.append)
    account = dash.vault.accounts()[0]
    account.url = "example.com"
    dash.vault.save(account)
    dash.open_website(account.id)
    assert opened == ["https://example.com"]
