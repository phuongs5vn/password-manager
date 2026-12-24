"""Tự điền có UI Automation, chạy trên trình duyệt giả. Phím gõ nhầm chỗ sẽ nằm lại ở chỗ đó."""
import time

import pytest

from app import sequence, uia
from app.typist import Fill, Outcome, Target, Typist
from app.uia import Field
from app.windows import Window
from tests.conftest import FakeBrowser

USER, SECRET = "an@example.com", "Mật khẩu ẩn 1!"
FILL = Fill(USER, SECRET, urls=("https://www.facebook.com",))


@pytest.fixture
def web():
    return FakeBrowser()


def script(text, urls=FILL.urls):
    return Fill(USER, SECRET, text, urls)


def run(web, fill=FILL, target=None, is_unlocked=lambda: True, **options):
    typist = Typist(is_unlocked=is_unlocked, reader=web, **web.options())
    target = target or Target(web.window, "chrome.exe", web.focused())
    return typist.run(fill, target, **options)


def secret_typed(web):
    """Phần mật khẩu đã gõ, ở bất kỳ ô nào."""
    return "".join(text for name, text in web.text.items() if name.startswith("password"))


# --------------------------------------------- không gõ vào thanh địa chỉ và ô tìm

@pytest.mark.parametrize("text", ["", sequence.TWO_PAGES, sequence.ONLY_PASSWORD, "{USERNAME}{WAIT 1}{PASSWORD}"])
def test_nothing_goes_into_the_address_bar(web, text):
    web.at = "bar"
    assert run(web, script(text)) is Outcome.BROWSER_UI
    assert web.keys == []


@pytest.mark.parametrize("url", ["chrome://new-tab-page/", "https://ntp.msn.com/edge/ntp"])
def test_nothing_goes_into_the_new_tab_search_box(web, url):
    web.url, web.fields, web.at = url, ["search"], "search"
    assert run(web, Fill(USER, SECRET, urls=("https://ntp.msn.com",))) is Outcome.BROWSER_UI
    assert web.keys == []


@pytest.mark.parametrize("after", [1, 5, len(USER)])
def test_moving_to_the_address_bar_while_typing_the_username(web, after):
    """Phím đầu tiên là Ctrl+A nên cộng thêm 1."""
    web.on_key = lambda count: setattr(web, "at", "bar") if count == after + 1 else None
    assert run(web) is Outcome.BROWSER_UI
    assert web.text == {"username": USER[:after]}


@pytest.mark.parametrize("after", [0, 1, 6])
def test_moving_to_the_address_bar_while_typing_the_password(web, after):
    web.at = "password"
    web.on_key = lambda count: setattr(web, "at", "bar") if count == after + 1 else None
    assert run(web) is Outcome.BROWSER_UI
    assert web.text == {"password": SECRET[:after]}


# ------------------------------------------------------------------- tìm đúng ô

def test_normal_page(web):
    assert run(web) is Outcome.DONE
    assert web.text == {"username": USER, "password": SECRET}
    assert "<enter>" not in web.keys


def test_text_filled_by_the_browser_is_replaced(web):
    web.text = {"username": "chu-co-san", "password": "cu"}
    assert run(web) is Outcome.DONE
    assert web.text == {"username": USER, "password": SECRET}


def test_cursor_in_the_password_field_types_only_the_password(web):
    web.at = "password"
    assert run(web) is Outcome.DONE
    assert web.text == {"password": SECRET}


@pytest.mark.parametrize("between", [1, 3])
def test_links_between_the_fields_are_skipped(web, between):
    web.fields = ["username", *(f"link{i}" for i in range(between)), "password"]
    assert run(web) is Outcome.DONE
    assert web.text == {"username": USER, "password": SECRET}


def test_password_field_too_far_for_tab_is_found_in_the_page(web):
    web.fields = ["username", *(f"link{i}" for i in range(6)), "password"]
    assert run(web) is Outcome.DONE
    assert web.text == {"username": USER, "password": SECRET}
    assert web.keys.count("<tab>") == 4


@pytest.mark.parametrize("fields", [["username"], ["username", "link", "link", "link", "link", "link"],
                                    ["username", "l", "l", "l", "l", "password1", "password2"]])
def test_no_single_password_field_means_no_password(web, fields):
    web.fields = fields
    assert run(web) is Outcome.NO_PASSWORD_FIELD
    assert secret_typed(web) == "" and SECRET not in "".join(web.text.values())


@pytest.mark.parametrize("place", ["body", "link"])
def test_cursor_outside_any_field_types_nothing(web, place):
    web.at = place
    assert run(web) is Outcome.NO_FIELD
    assert run(web, script("{USERNAME}{WAIT 1}{PASSWORD}")) is Outcome.NO_FIELD
    assert web.keys == []


@pytest.mark.parametrize("text", [sequence.ONLY_PASSWORD, "{USERNAME}{WAIT 1}{PASSWORD}"])
def test_never_types_the_password_into_a_plain_field(web, text):
    assert run(web, script(text)) is Outcome.NOT_PASSWORD
    assert SECRET[:2] not in "".join(web.text.values())


def test_leaving_the_password_field_stops_the_password(web):
    web.at = "password"
    web.on_key = lambda count: setattr(web, "at", "username") if count == 4 else None
    assert run(web) is Outcome.FIELD_CHANGED
    assert web.text == {"password": SECRET[:3]}


def test_username_does_not_spill_into_the_password_field(web):
    web.on_key = lambda count: setattr(web, "at", "password") if count == 4 else None
    assert run(web) is Outcome.FIELD_CHANGED
    assert web.text == {"username": USER[:3]}


# ------------------------------------------------------------ trang và tiêu đề

def test_title_may_change_while_the_domain_still_matches(web):
    def rename(count):
        web.window = Window(web.window.handle, f"({count}) Facebook", web.window.pid)

    web.on_key = rename
    assert run(web) is Outcome.DONE
    assert web.text == {"username": USER, "password": SECRET}


def test_title_change_without_a_readable_domain_stops(web):
    web.url = ""
    web.on_key = lambda count: (setattr(web, "window", Window(100, "Tab khác", web.window.pid))
                                if count == len(USER) + 4 else None)
    assert run(web) is Outcome.TITLE_CHANGED
    assert secret_typed(web) == SECRET[:1]


@pytest.mark.parametrize("after", [3, len(USER) + 1, len(USER) + 6])
def test_switching_to_a_tab_of_another_site_stops(web, after):
    web.on_key = lambda count: (web.go("https://xau.example", ["username", "password"], "password")
                                if count == after else None)
    assert run(web) is Outcome.PAGE_CHANGED
    typed_before = "".join(key for key in web.keys if len(key) == 1)
    assert typed_before == (USER + SECRET)[:len(typed_before)] and len(web.keys) == after


def test_page_not_matching_the_account_is_refused_unless_approved(web):
    web.url = "https://facebook.com.dangnhap.example/x"
    assert run(web) is Outcome.PAGE_CHANGED
    assert web.keys == []
    agreed = Fill(USER, SECRET, urls=FILL.urls, approved="https://facebook.com.dangnhap.example/y")
    assert run(web, agreed) is Outcome.DONE


def test_window_change_and_lock_still_stop_everything(web):
    state = {"open": True}
    web.on_key = lambda count: state.update(open=False) if count == len(USER) + 6 else None
    assert run(web, is_unlocked=lambda: state["open"]) is Outcome.LOCKED
    assert secret_typed(web) == SECRET[:3]
    other = FakeBrowser()
    other.on_key = lambda count: setattr(other, "window", Window(5, "Zalo", 6)) if count == 2 else None
    assert run(other) is Outcome.WINDOW_CHANGED
    assert len(other.keys) == 2


# ------------------------------------------------------------- đăng nhập hai trang

@pytest.fixture
def two_pages(web):
    """Trang mật khẩu hiện ra sau 3 lần hỏi, giống lúc trang đang tải."""
    def submit():
        web.go("https://m.facebook.com/buoc-2", ["password"], "password", "Bước 2 - Google Chrome")
        web.hidden = 3

    web.fields = ["username"]
    web.on_enter = submit
    return web


def test_two_pages(two_pages):
    assert run(two_pages, script(sequence.TWO_PAGES)) is Outcome.DONE
    assert two_pages.text == {"username": USER, "password": SECRET}


def test_two_pages_started_on_the_second_page(two_pages):
    two_pages.on_enter()
    two_pages.hidden = 0
    assert run(two_pages, script(sequence.TWO_PAGES)) is Outcome.DONE
    assert two_pages.text == {"password": SECRET}


def test_second_page_of_another_site_gets_no_password(two_pages):
    two_pages.on_enter = lambda: two_pages.go("https://xau.example", ["password"], "password")
    assert run(two_pages, script(sequence.TWO_PAGES)) is Outcome.PAGE_CHANGED
    assert secret_typed(two_pages) == ""


@pytest.mark.parametrize("text", [sequence.TWO_PAGES, "{USERNAME}{ENTER}{WAIT_PASSWORD}{PASSWORD}{ENTER}"])
def test_password_page_that_never_comes(two_pages, text):
    two_pages.on_enter = lambda: None
    assert run(two_pages, script(text)) is Outcome.PASSWORD_LEFT
    assert two_pages.text == {"username": USER}


def test_unreadable_page_after_enter_gets_no_blind_password(two_pages):
    two_pages.on_enter = lambda: setattr(two_pages, "answers", False)
    assert run(two_pages, script(sequence.TWO_PAGES)) is Outcome.PASSWORD_LEFT
    two_pages.answers, two_pages.at = True, "username"
    assert run(two_pages, script("{USERNAME}{ENTER}{WAIT 2}{PASSWORD}")) is Outcome.PAGE_UNKNOWN
    assert secret_typed(two_pages) == ""


# -------------------------------------------------------- UI Automation không trả lời

def test_first_empty_answers_are_retried(web):
    target = Target(web.window, "chrome.exe", web.focused())
    web.hidden = 4
    assert run(web, target=target) is Outcome.DONE
    assert web.text == {"username": USER, "password": SECRET}


def test_without_answers_the_old_way_still_works(web):
    web.answers = False
    assert run(web) is Outcome.DONE
    assert web.keys == [*USER, "<tab>", *SECRET]


def test_without_answers_a_new_title_still_stops_the_password(web):
    web.answers = False
    web.on_key = lambda count: (setattr(web, "window", Window(100, "Tab khác", web.window.pid))
                                if count == len(USER) + 3 else None)
    assert run(web) is Outcome.TITLE_CHANGED
    assert web.keys == [*USER, "<tab>", *SECRET[:2]]


def test_without_answers_waiting_for_the_password_stops(web):
    web.answers = False
    assert run(web, script(sequence.TWO_PAGES)) is Outcome.PASSWORD_LEFT
    assert web.keys == [*USER, "<enter>"]


def test_answers_that_vanish_during_the_password_stop_it(web):
    web.at = "password"
    web.on_key = lambda count: setattr(web, "answers", False) if count == 4 else None
    assert run(web) is Outcome.FIELD_CHANGED
    assert web.text == {"password": SECRET[:3]}


def test_broken_script_types_nothing(web):
    assert run(web, script("{XÓA}")) is Outcome.BAD_SEQUENCE
    assert web.keys == []


# ------------------------------------------------------- trả con trỏ về cửa sổ đích

def test_returns_to_the_target_only_after_enter_is_released(web):
    target, order = Target(web.window, "chrome.exe", web.focused()), []
    chrome, web.window, web.held = web.window, Window(1, "", 1), 5

    def activate(handle):
        order.append((handle, web.held))
        web.window = chrome

    web.activate = activate
    assert run(web, target=target, bring_front=True) is Outcome.DONE
    assert order == [(100, -1)]


def test_target_that_cannot_come_back_gets_nothing(web):
    target = Target(web.window, "chrome.exe", web.focused())
    web.window = Window(1, "", 1)
    assert run(web, target=target, bring_front=True) is Outcome.WINDOW_CHANGED
    assert web.keys == []


# ------------------------------------------------------------- luồng UI Automation

class SlowClient:
    """Trả lời lần lượt theo danh sách. Số là thời gian treo, lỗi thì ném ra."""

    def __init__(self, answers):
        self.answers = answers

    def begin(self):
        pass

    def focused(self):
        answer = self.answers.pop(0) if self.answers else Field("Edit")
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, float):
            time.sleep(answer)
        return Field("Edit")

    def close(self):
        pass


@pytest.fixture
def make_reader(monkeypatch):
    monkeypatch.setattr(uia.Reader, "TIMEOUT", 0.05)
    readers = []

    def make(*answers):
        answers = list(answers)
        readers.append(uia.Reader(lambda: SlowClient(answers)))
        return readers[-1]

    yield make
    for reader in readers:
        reader.close()


def test_reader_answers_and_survives_errors(make_reader):
    reader = make_reader(OSError("ô vừa biến mất"), None)
    assert reader.focused() is None
    assert reader.focused() == Field("Edit")


def test_reader_gives_up_on_a_stuck_answer_then_works_again(make_reader):
    reader = make_reader(0.3)
    started = time.perf_counter()
    assert reader.focused() is None
    assert time.perf_counter() - started < 0.25
    assert reader.focused() == Field("Edit")


def test_stuck_reader_stops_delaying_every_key(make_reader):
    reader = make_reader(0.3, 0.3)
    assert [reader.focused(), reader.focused()] == [None, None]
    started = time.perf_counter()
    assert reader.focused() is None and time.perf_counter() - started < 0.02
    reader.begin()
    assert reader.focused() == Field("Edit")


def test_reader_without_ui_automation(monkeypatch):
    def missing():
        raise ImportError("comtypes")

    reader = uia.Reader(missing)
    reader.begin()
    assert reader.focused() is None and reader.focus_only_password() is False
    reader.close()
