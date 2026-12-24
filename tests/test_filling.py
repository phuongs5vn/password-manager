"""Từ lúc bấm nút hoặc phím tắt đến lúc phím rơi vào ô, trên trình duyệt giả."""
import time
from dataclasses import replace

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog

from app import sequence
from app.typist import Outcome
from app.ui import dialogs, filling
from app.ui.account_dialog import AccountDialog
from app.ui.chooser import Chooser
from app.vault import Account
from app.windows import Window
from tests.conftest import SAMPLE, FakeBrowser

FILLED = {"username": SAMPLE.username, "password": SAMPLE.password}


@pytest.fixture
def desktop():
    return FakeBrowser()


@pytest.fixture
def choosers(monkeypatch):
    """Trả lời bảng chọn thay cho người dùng. Mặc định là bấm Esc."""
    class Choosers(list):
        reply = staticmethod(lambda chooser: False)

    log = Choosers()

    def fake(chooser):
        log.append([chooser.list.item(i).text().split("\n")[0] for i in range(chooser.list.count())])
        return QDialog.Accepted if log.reply(chooser) else QDialog.Rejected

    monkeypatch.setattr(Chooser, "exec", fake)
    return log


@pytest.fixture
def options(monkeypatch):
    """Trả lời câu hỏi có nhiều lựa chọn, ví dụ khi tài khoản chưa có địa chỉ."""
    class Options(list):
        answer = None

    log = Options()
    monkeypatch.setattr(dialogs, "choose", lambda parent, title, text, choices: log.append(text) or log.answer)
    return log


def outcome(controller, qtbot, press):
    with qtbot.waitSignal(controller.autofill.finished, timeout=4000) as signal:
        press()
    assert controller.window is None or signal.args[0].value in controller.window.status.text()
    return signal.args[0]


@pytest.fixture
def hotkey(controller, qtbot):
    return lambda: outcome(controller, qtbot, controller.hotkey.pressed.emit)


@pytest.fixture
def press_button(controller, qtbot):
    return lambda: outcome(controller, qtbot, controller.window.vault_page.toggle_autofill)


# ----------------------------------------------- lỗi gõ vào thanh địa chỉ của trình duyệt

def test_button_then_alt_tab_with_the_cursor_in_the_address_bar(dash, desktop, press_button):
    """Bấm nút, chuyển sang Chrome khi đang đếm, con trỏ nằm ở thanh địa chỉ: không gõ gì."""
    desktop.at = "bar"
    assert press_button() is Outcome.BROWSER_UI
    assert desktop.keys == []


def test_hotkey_with_the_cursor_in_the_address_bar(dash, desktop, hotkey, choosers):
    desktop.at = "bar"
    assert hotkey() is Outcome.BROWSER_UI
    assert desktop.keys == [] and choosers == []


@pytest.mark.parametrize("from_button", [True, False])
def test_address_bar_after_the_choice_was_made(dash, desktop, hotkey, press_button, messages, monkeypatch, from_button):
    """Con trỏ nhảy lên thanh địa chỉ đúng lúc app đang hỏi lại."""
    desktop.url = "https://trang-khac.example"
    monkeypatch.setattr(dialogs, "ask", lambda *args: setattr(desktop, "at", "bar") or True)
    monkeypatch.setattr(Chooser, "exec", lambda chooser: chooser.search_bar.setText("face") or QDialog.Accepted)
    assert (press_button if from_button else hotkey)() is Outcome.BROWSER_UI
    assert desktop.keys == []


# --------------------------------------------------------------------- phím tắt

def test_hotkey_fills_at_once_when_the_domain_matches_one_account(dash, desktop, hotkey, choosers):
    dash.vault.save(Account(title="Khác", username="khac", password="khac", url="https://khac.example"))
    dash.load_data()
    dash.table.selectRow(1)  # dòng đang chọn không còn ý nghĩa với phím tắt
    assert hotkey() is Outcome.DONE
    assert desktop.text == FILLED and choosers == []


def test_hotkey_asks_when_two_accounts_share_the_domain(dash, desktop, hotkey, choosers):
    dash.vault.save(Account(title="Facebook phụ", username="phu@example.com", password="phu", url="facebook.com"))
    choosers.reply = lambda chooser: chooser.list.setCurrentRow(1) or True
    assert hotkey() is Outcome.DONE
    assert choosers == [["Facebook", "Facebook phụ"]]
    assert desktop.text == {"username": "phu@example.com", "password": "phu"}


def test_hotkey_asks_when_only_the_title_matches(dash, desktop, hotkey, choosers):
    desktop.url = ""
    assert hotkey() is Outcome.CANCELLED
    assert choosers == [["Facebook"]] and desktop.keys == []
    choosers.reply = lambda chooser: True
    assert hotkey() is Outcome.DONE
    assert desktop.text == FILLED


def test_nothing_matches_gives_an_empty_chooser_with_search(dash, desktop, hotkey, choosers, messages):
    desktop.go("https://trang-khac.example", ["username", "password"], "username")

    def reply(chooser):
        assert chooser.empty.isVisibleTo(chooser) and not chooser.btn_fill.isEnabled()
        assert not chooser.remember.isVisibleTo(chooser)  # trình duyệt thì không ghi nhớ
        chooser.accept()                                  # Enter khi chưa có dòng nào thì không làm gì
        assert chooser.result() != QDialog.Accepted
        chooser.search_bar.setText("FACE")
        return chooser.selected().title == "Facebook"

    choosers.reply = reply
    assert hotkey() is Outcome.DONE
    assert choosers == [[]] and desktop.text == FILLED
    [(title, text)] = messages
    assert title == "Địa chỉ không khớp" and "facebook.com" in text and "trang-khac.example" in text


def test_program_is_remembered_and_can_be_forgotten(dash, desktop, hotkey, choosers, monkeypatch):
    monkeypatch.setattr(desktop, "program", lambda pid: "game.exe")
    desktop.url, desktop.window = "", Window(100, "Đăng nhập Facebook", 9)
    dash.autofill._program = desktop.program
    choosers.reply = lambda chooser: chooser.remember.setChecked(True) or True
    assert hotkey() is Outcome.DONE
    assert dash.vault.accounts()[0].programs == ("game.exe",)
    desktop.window = Window(100, "Tiêu đề không liên quan", 9)
    assert hotkey() is Outcome.DONE and len(choosers) == 1

    dialog = AccountDialog(dash.vault, None, dash.vault.accounts()[0])
    assert "game.exe" in dialog.programs_label.text()
    dialog.btn_forget.click()
    dialog.save_data()
    assert dash.vault.accounts()[0].programs == ()


def test_hotkey_again_while_counting_cancels(controller, dash, desktop, qtbot):
    dash.toggle_autofill()
    controller.hotkey.pressed.emit()
    qtbot.waitUntil(lambda: not controller.autofill.active)
    assert desktop.keys == [] and "Đã hủy" in controller.window.status.text()


# ------------------------------------------------------------------- hỏi lại tên miền

@pytest.mark.parametrize("agree", [True, False])
def test_button_on_a_page_of_another_domain_asks(dash, desktop, press_button, messages, agree):
    desktop.url = "https://facebook.com.dangnhap.example/login"
    messages.answer = agree
    assert press_button() is (Outcome.DONE if agree else Outcome.CANCELLED)
    assert desktop.text == (FILLED if agree else {})
    [(_, text)] = messages
    assert "facebook.com\n" in text and "facebook.com.dangnhap.example" in text


def test_unencrypted_page_of_the_right_domain_asks_too(dash, desktop, press_button, messages):
    desktop.url, messages.answer = "http://facebook.com/login", False
    assert press_button() is Outcome.CANCELLED
    assert "không mã hóa" in messages[0][1] and desktop.keys == []


@pytest.mark.parametrize("answer, saved", [(0, "https://facebook.com"), (1, ""), (None, "")])
def test_account_without_a_url_asks_once(dash, desktop, press_button, options, answer, saved):
    dash.vault.save(replace(dash.vault.accounts()[0], url=""))
    options.answer = answer
    assert press_button() is (Outcome.CANCELLED if answer is None else Outcome.DONE)
    assert dash.vault.accounts()[0].url == saved
    assert desktop.text == ({} if answer is None else FILLED)
    if saved:
        assert press_button() is Outcome.DONE and len(options) == 1


def test_page_that_changes_while_asking_gets_nothing(dash, desktop, press_button, monkeypatch):
    desktop.url = "https://trang-khac.example"

    def ask(*args):
        desktop.url = "https://trang-thu-ba.example"
        return True

    monkeypatch.setattr(dialogs, "ask", ask)
    assert press_button() is Outcome.PAGE_CHANGED
    assert desktop.keys == []


# ------------------------------------------------------------- điền nốt mật khẩu lần sau

@pytest.fixture
def username_done(dash, desktop, hotkey):
    """Trang hai bước, đọc được trang đầu nhưng trang sau thì không."""
    dash.vault.save(replace(dash.vault.accounts()[0], fill_sequence=sequence.TWO_PAGES))
    desktop.on_enter = lambda: setattr(desktop, "answers", False)
    assert hotkey() is Outcome.PASSWORD_LEFT
    desktop.at, desktop.window = "password", Window(100, "Bước hai", 9)
    desktop.keys.clear()


def test_second_press_types_only_the_password(username_done, desktop, hotkey, choosers):
    assert hotkey() is Outcome.DONE
    assert desktop.keys == [*SAMPLE.password] and choosers == []


def test_second_press_in_another_window_starts_over(username_done, desktop, hotkey, choosers):
    desktop.window = Window(200, "Cửa sổ khác", 9)
    assert hotkey() is Outcome.CANCELLED
    assert desktop.keys == [] and choosers == [[]]


def test_second_press_after_a_minute_starts_over(username_done, desktop, hotkey, choosers, monkeypatch):
    later = time.monotonic() + 61
    monkeypatch.setattr(filling.time, "monotonic", lambda: later)
    assert hotkey() is Outcome.CANCELLED
    assert desktop.keys == [] and choosers == [[]]


# ------------------------------------------------------------------------ bảng chọn

@pytest.fixture
def open_chooser(controller, dash, desktop, qtbot):
    """Bảng chọn thật, đang chờ người dùng."""
    dash.vault.save(Account(title="Facebook phụ", username="phu@example.com", password="phu", url="facebook.com"))
    found = []

    def act(action):
        def look():
            widget = QApplication.activeModalWidget()
            if isinstance(widget, Chooser):
                timer.stop()
                found.append(widget)
                action(widget)

        timer = QTimer(interval=5)
        timer.timeout.connect(look)
        timer.start()
        with qtbot.waitSignal(controller.autofill.finished, timeout=4000) as signal:
            controller.hotkey.pressed.emit()
        assert found
        return signal.args[0]

    return act


def test_chooser_with_the_keyboard(open_chooser, desktop, qtbot):
    def act(chooser):
        texts = [chooser.list.item(i).text() for i in range(chooser.list.count())]
        assert "phu@example.com" in texts[1] and not any(SAMPLE.password in text for text in texts)
        assert "Facebook" in chooser.title_label.text() and "facebook.com" in chooser.site_label.text()
        qtbot.keyClick(chooser.search_bar, Qt.Key_Down)
        qtbot.keyClick(chooser.search_bar, Qt.Key_Return)

    assert open_chooser(act) is Outcome.DONE
    assert desktop.text == {"username": "phu@example.com", "password": "phu"}


def test_escape_closes_the_chooser(open_chooser, desktop, qtbot):
    assert open_chooser(lambda chooser: qtbot.keyClick(chooser.search_bar, Qt.Key_Escape)) is Outcome.CANCELLED
    assert desktop.keys == []


def test_locking_closes_the_chooser_and_types_nothing(controller, open_chooser, desktop):
    assert open_chooser(lambda chooser: controller.session.lock()) is Outcome.LOCKED
    assert desktop.keys == [] and QApplication.activeModalWidget() is None


# --------------------------------------------------------------------- sửa kịch bản

def test_script_presets_and_custom_text(dash, messages):
    dialog = AccountDialog(dash.vault, None, dash.vault.accounts()[0])
    dialog.tabs.setCurrentWidget(dialog.fill_tab)
    assert dialog._sequence() == "" and not dialog.custom_input.isVisibleTo(dialog)
    dialog.sequence_input.choose(sequence.TWO_PAGES)
    dialog.extra_urls_input.setPlainText("https://accounts.google.com\n\n  https://b.example ")
    dialog.save_data()
    saved = dash.vault.accounts()[0]
    assert saved.fill_sequence == sequence.TWO_PAGES
    assert saved.extra_urls == ("https://accounts.google.com", "https://b.example")

    dialog = AccountDialog(dash.vault, None, saved)
    dialog.tabs.setCurrentWidget(dialog.fill_tab)
    assert dialog.sequence_input.currentData() == sequence.TWO_PAGES
    dialog.sequence_input.setCurrentIndex(dialog.sequence_input.count() - 1)
    assert dialog.custom_input.isVisibleTo(dialog)
    dialog.custom_input.setText("{USERNAME}{DELETE}")
    dialog.save_data()
    assert "{DELETE}" in messages[-1][1] and dash.vault.accounts()[0].fill_sequence == sequence.TWO_PAGES
    dialog.custom_input.setText("{USERNAME}{WAIT 2}{PASSWORD}")
    dialog.save_data()
    assert dash.vault.accounts()[0].fill_sequence == "{USERNAME}{WAIT 2}{PASSWORD}"
