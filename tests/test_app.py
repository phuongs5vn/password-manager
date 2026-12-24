"""Thử cả app qua giao diện, với bàn phím, phím tắt và clipboard giả."""
from dataclasses import replace

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QLineEdit

from app import legacy
from app.ui import dashboard as dashboard_module
from app.ui import dialogs
from app.ui.account_dialog import AccountDialog
from app.ui.data_tab import BackupPasswordDialog
from app.ui.generator_dialog import PasswordGeneratorDialog
from app.ui.login import LoginView, WelcomeView
from app.ui.migration_dialog import MigrationDialog
from app.ui.password_form import ChangePasswordDialog
from app.ui.recycle_bin import RecycleBinDialog
from app.ui.settings_dialog import SettingsDialog
from app.vault import Account

from tests.conftest import PASSWORD, SAMPLE, unlock

REAL_ASK = dialogs.ask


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

def test_editing_one_field_keeps_the_rest(dash, monkeypatch):
    [before] = dash.vault.accounts()
    edit(monkeypatch, dash, lambda dialog: dialog.title_input.setText("Tên mới"))
    [saved] = dash.vault.accounts()
    assert saved == replace(before, title="Tên mới")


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


def test_lock_now_button(controller, dash, desktop, qtbot):
    controller.session.set_pin(PASSWORD, "482915")
    dash.toggle_autofill()
    qtbot.mouseClick(dash.btn_lock, Qt.LeftButton)
    assert not controller.session.is_open and controller.dashboard is None
    assert controller.login.isVisible()
    assert controller.hotkey._api.active == [] and dash.table.rowCount() == 0
    qtbot.wait(60)
    assert desktop.keys == []  # đang đếm giờ tự điền thì cũng hủy
    controller.login.password_input.setText("482915")  # PIN mở lại được như khi tự khóa
    controller.login.process_auth()
    assert titles(controller.dashboard) == ["Facebook"]


def test_lock_now_works_with_auto_lock_off(controller, dash, qtbot):
    dash.vault.set_settings(auto_lock=False)
    controller.session.apply_auto_lock()
    qtbot.mouseClick(dash.btn_lock, Qt.LeftButton)
    assert not controller.session.is_open and controller.login.isVisible()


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

    QTimer.singleShot(50, lambda: AccountDialog(dash.vault, None, SAMPLE, dash).exec())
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
    assert clip.history == []  # mật khẩu không vào Win+V
    dash.copy_username()
    assert clip.text == SAMPLE.username and clip.history == [SAMPLE.username]


def test_copying_by_hand_from_password_fields_also_stays_private(controller, dash, clip, qtbot, monkeypatch):
    """Ctrl+C, Ctrl+X trong ô hiện mật khẩu không được đi qua clipboard thường của Qt."""
    monkeypatch.setattr(QLineEdit, "copy", lambda self: pytest.fail("đi qua clipboard thường"))
    before = QApplication.clipboard().text()
    dialog = PasswordGeneratorDialog(controller.clipboard.copy_secret)
    qtbot.addWidget(dialog)
    password = dialog.result_display.text()
    dialog.result_display.selectAll()
    qtbot.keyClick(dialog.result_display, Qt.Key_C, Qt.ControlModifier)
    assert clip.text == password
    qtbot.keyClick(dialog.result_display, Qt.Key_X, Qt.ControlModifier)
    assert dialog.result_display.text() == password  # ô chỉ đọc thì không cắt mất chữ

    account = AccountDialog(dash.vault, controller.clipboard.copy_secret, SAMPLE)
    qtbot.addWidget(account)
    field = account.password_input
    clip.text = ""
    field.selectAll()
    qtbot.keyClick(field, Qt.Key_C, Qt.ControlModifier)
    assert clip.text == ""  # đang che thì không chép được
    field.setEchoMode(QLineEdit.Normal)
    field.selectAll()
    qtbot.keyClick(field, Qt.Key_X, Qt.ControlModifier)
    assert clip.text == SAMPLE.password and field.text() == ""
    qtbot.keyClicks(field, "gõ được bình thường".encode("ascii", "ignore").decode())
    assert field.text()
    assert clip.history == [] and QApplication.clipboard().text() == before
    controller.clipboard.clear_now()
    assert clip.text == ""  # và cũng tự xóa như nút Chép mật khẩu


def test_locking_clears_our_password_from_the_clipboard_at_once(controller, dash, clip):
    dash.copy_password()
    controller.session.lock()
    assert clip.text == ""


def test_locking_keeps_what_the_user_copied_later(controller, dash, clip):
    dash.copy_password()
    clip.text = "thứ người dùng vừa chép"
    controller.session.lock()
    assert clip.text == "thứ người dùng vừa chép"


def test_locking_with_a_busy_clipboard_retries(controller, dash, clip, monkeypatch, qtbot):
    dash.copy_password()
    failures = [OSError(), OSError()]
    paste = controller.clipboard._paste
    controller.clipboard.RETRY_MS = 5
    controller.clipboard._paste = lambda: paste() if not failures else (_ for _ in ()).throw(failures.pop())
    controller.session.lock()  # clipboard bận không được cản việc khóa
    assert not controller.session.is_open
    qtbot.waitUntil(lambda: clip.text == "")


def test_open_website_adds_scheme(dash, monkeypatch):
    opened = []
    monkeypatch.setattr(dashboard_module.webbrowser, "open", opened.append)
    account = dash.vault.accounts()[0]
    account.url = "example.com"
    dash.vault.save(account)
    dash.open_website(account.id)
    assert opened == ["https://example.com"]


# ---------------------------------------------------- tạo kho, đổi mật khẩu chính

@pytest.mark.parametrize("first, second, understood, expected", [
    ("ngắn quá", "ngắn quá", True, "12 ký tự"),
    (PASSWORD, PASSWORD + "x", True, "chưa giống"),
    (PASSWORD, PASSWORD, False, "đã hiểu"),
])
def test_create_vault_rules(controller, messages, first, second, understood, expected):
    form = controller.login.form
    form.first.setText(first)
    form.second.setText(second)
    form.understood.setChecked(understood)
    controller.login.create()
    assert expected in messages[-1][1]
    assert not controller.session.vault.exists()


def test_wrong_password_then_right(controller, dash):
    controller.session.lock()
    controller.login.password_input.setText("sai mat khau roi")
    controller.login.process_auth()
    assert "Sai" in controller.login.notice.text() and not controller.session.is_open
    assert titles(unlock(controller)) == ["Facebook"]


def test_broken_vault_file_is_never_replaced(controller, dash, qtbot):
    controller.session.lock()
    path = controller.session.vault.path
    path.write_bytes(b"khong phai sqlite")
    assert isinstance(controller.login, LoginView)
    controller.login.password_input.setText(PASSWORD)
    controller.login.process_auth()
    assert "hỏng" in controller.login.notice.text()
    assert path.read_bytes() == b"khong phai sqlite"


def test_change_password_dialog(controller, dash, qtbot, messages):
    dialog = ChangePasswordDialog(dash.vault)
    qtbot.addWidget(dialog)
    dialog.current.setText("sai mat khau roi")
    for field in (dialog.form.first, dialog.form.second):
        field.setText("mot cum tu gia khac")
    dialog.form.understood.setChecked(True)
    dialog.save()
    assert "Sai mật khẩu" in messages[-1][1]
    dialog.current.setText(PASSWORD)
    dialog.save()
    assert dialog.result() == QDialog.Accepted
    controller.session.lock()
    assert not controller.session.unlock_password(PASSWORD)
    assert controller.session.unlock_password("mot cum tu gia khac")


# ------------------------------------------------------------------------- PIN

def test_pin_through_the_screens(controller, dash, qtbot, messages):
    settings = SettingsDialog(controller.session)
    qtbot.addWidget(settings)
    assert not settings.btn_remove_pin.isEnabled()
    messages.secrets = ["sai mat khau roi"]
    settings.set_pin()
    assert "chưa đúng" in messages[-1][1] and not controller.session.has_pin
    messages.secrets = [PASSWORD, "482915", "482916"]
    settings.set_pin()
    assert "chưa giống" in messages[-1][1] and not controller.session.has_pin
    messages.secrets = [PASSWORD, "482915", "482915"]
    settings.set_pin()
    assert controller.session.has_pin and settings.btn_remove_pin.isEnabled()

    controller.session.lock()
    login = controller.login
    assert "PIN" in login.title_label.text()
    for left in (4, 3, 2, 1):
        login.password_input.setText("000000")
        login.process_auth()
        assert f"còn {left} lần" in login.notice.text()
    login.password_input.setText("000000")
    login.process_auth()
    assert login.password_input.placeholderText() == "Mật khẩu chính"
    assert titles(unlock(controller)) == ["Facebook"]


# ---------------------------------------------------------------- chuyển kho cũ

def test_migration_through_the_screens(controller, tmp_path, monkeypatch, messages, qtbot):
    from tests.test_legacy import OLD_PASSWORD, OldVault
    old = OldVault(tmp_path / "app" / "vault.db")
    old.build()
    welcome = WelcomeView(controller.session)  # app_dir của test trỏ tới tmp_path/app
    qtbot.addWidget(welcome)
    assert welcome.legacy_path == old.path

    messages.answer = False
    welcome.create()  # có kho cũ thì hỏi lại trước khi tạo kho trống
    assert "trống" in messages[-1][0] and not controller.session.vault.exists()

    def fill(dialog):
        dialog.old_secret.setText("sai")
        dialog.form.first.setText(PASSWORD)
        dialog.form.second.setText(PASSWORD)
        dialog.form.understood.setChecked(True)
        dialog.migrate()
        assert "còn nguyên" in messages[-1][1] and dialog.vault is None
        dialog.old_secret.setText(OLD_PASSWORD)
        dialog.migrate()
        return dialog.result()

    monkeypatch.setattr(MigrationDialog, "exec", fill)
    welcome.migrate(welcome.legacy_path)
    assert "2 tài khoản, cùng 1 mục" in messages[-1][1] and "không cần" in messages[-1][1]
    assert titles(controller.dashboard) == ["Facebook", "Ngân hàng Mẫu"]
    assert legacy.fingerprint(old.path) == old.before


# ------------------------------------------------------------- sao lưu, xuất, nhập

@pytest.fixture
def data_tab(controller, dash, qtbot, monkeypatch, tmp_path):
    settings = SettingsDialog(controller.session)
    qtbot.addWidget(settings)
    settings.data_tab.chosen = str(tmp_path / "file.pmbackup")
    for name in ("getSaveFileName", "getOpenFileName"):
        monkeypatch.setattr(QFileDialog, name, lambda *a: (settings.data_tab.chosen, ""))

    def fill(dialog):
        dialog.form.first.setText("mật khẩu sao lưu")
        dialog.form.second.setText("mật khẩu sao lưu")
        dialog.form.understood.setChecked(True)
        dialog.save()
        return dialog.result()

    monkeypatch.setattr(BackupPasswordDialog, "exec", fill)
    return settings.data_tab


def test_backup_then_import_through_the_screens(dash, data_tab, messages, monkeypatch, tmp_path):
    data_tab.btn_backup.click()  # hủy ở bước hỏi mật khẩu chính
    assert not list(tmp_path.glob("*.pmbackup"))
    messages.secrets = ["sai mat khau roi"]
    data_tab.btn_backup.click()
    assert "chưa đúng" in messages[-1][1] and not list(tmp_path.glob("*.pmbackup"))
    messages.secrets = [PASSWORD]
    data_tab.btn_backup.click()
    assert "1 tài khoản" in messages[-1][1] and dash.vault.setting("last_backup_at")

    for choice, expected in ((None, 1), (0, 1), (1, 2)):
        monkeypatch.setattr(dialogs, "choose", lambda *a: choice)
        messages.secrets = ["mật khẩu sao lưu"]
        data_tab.btn_import.click()
        assert len(dash.vault.accounts()) == expected
    messages.secrets = ["sai"]
    data_tab.btn_import.click()
    assert "Sai mật khẩu sao lưu" in messages[-1][1]


def test_json_export_warns_first_and_asks_for_the_password(dash, data_tab, messages, tmp_path):
    data_tab.chosen = str(tmp_path / "xuat.json")
    messages.answer = False
    messages.secrets = [PASSWORD]
    data_tab.btn_export.click()
    assert "đọc được" in messages[-1][1] and messages.secrets == [PASSWORD]
    messages.answer, messages.secrets = True, []
    data_tab.btn_export.click()
    assert not (tmp_path / "xuat.json").exists()
    messages.secrets = [PASSWORD]
    data_tab.btn_export.click()
    assert "Giả-1!" in (tmp_path / "xuat.json").read_text(encoding="utf-8")


def test_lock_during_an_export_writes_nothing(controller, dash, data_tab, messages, monkeypatch, tmp_path):
    def lock_then_answer(*args):
        controller.session.lock()
        return str(tmp_path / "xuat.json"), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", lock_then_answer)
    messages.secrets = [PASSWORD]
    data_tab.btn_export.click()
    assert not (tmp_path / "xuat.json").exists()


def test_delete_old_file_button(dash, data_tab, messages, tmp_path):
    assert data_tab.btn_delete_old.isHidden()
    old = tmp_path / "cu.db"
    old.write_bytes(b"gia")
    dash.vault.set_settings(legacy_file={"path": str(old), "sha256": legacy.fingerprint(old)})
    data_tab.update_old_file()
    assert not data_tab.btn_delete_old.isHidden() and not data_tab.btn_delete_old.isEnabled()
    messages.secrets = [PASSWORD]
    data_tab.btn_backup.click()
    assert data_tab.btn_delete_old.isEnabled() and old.exists()
    messages.secrets = [PASSWORD]
    data_tab.btn_delete_old.click()
    assert not old.exists() and data_tab.btn_delete_old.isHidden()
