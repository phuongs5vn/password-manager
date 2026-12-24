"""Luồng chính của app sau khi tách file: phải giống bản gốc."""
import pytest
from PySide6.QtWidgets import QMessageBox

from app import autofill, backup
from app.ui import dashboard as dashboard_module
from app.ui.account_dialog import AccountDialog
from app.ui.login import LoginView
from app.ui.recycle_bin import RecycleBinDialog
from app.vault import init_db


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    monkeypatch.setattr(dashboard_module.keyboard, "add_hotkey", lambda *a, **k: None)
    monkeypatch.setattr(dashboard_module, "perform_autofill", lambda *a: None)
    monkeypatch.setattr(autofill, "pyautogui", None)
    init_db()


def add(title, username, password):
    dialog = AccountDialog()
    dialog.title_input.setText(title)
    dialog.username_input.setText(username)
    dialog.password_input.setText(password)
    dialog.save_data()


def titles(dash):
    return [dash.table.item(r, 1).text() for r in range(dash.table.rowCount())]


def test_login_add_delete_restore(qtbot):
    login = LoginView()
    qtbot.addWidget(login)
    login.password_input.setText("mat-khau-gia")
    login.process_auth()
    dash = login.dash
    qtbot.addWidget(dash)

    add("Facebook", "an@example.com", "gia-1")
    add("GitHub", "an", "gia-2")
    dash.load_data()
    assert titles(dash) == ["Facebook", "GitHub"]

    dash.search_bar.setText("git")
    assert titles(dash) == ["GitHub"]
    dash.table.setCurrentCell(0, 1)
    dash.action_handler("delete")
    dash.search_bar.setText("")
    assert titles(dash) == ["Facebook"]

    bin_dialog = RecycleBinDialog()
    qtbot.addWidget(bin_dialog)
    bin_dialog.table.setCurrentCell(0, 1)
    bin_dialog.restore_account()
    dash.load_data()
    assert titles(dash) == ["Facebook", "GitHub"]
    dash.inactivity_timer.stop()


def test_export_import(qtbot, tmp_path):
    add("Tiếng Việt", "ần", "mật khẩu giả")
    out = tmp_path / "xuat.json"
    assert backup.export_json(out) == 1
    assert backup.import_json(out) == 1
