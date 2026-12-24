from dataclasses import replace
from datetime import date

import pytest

from app import weekly
from app.health import Checker
from app.ui import dialogs, weekly_card
from app.ui.account_dialog import AccountDialog
from app.vault import Account, Anchor, Vault
from app.weekly import Situation, Task
from tests.conftest import PASSWORD, unlock

STRONG = "k7#Vq9!mXz2$Lp-{}"
ANCHORS = [Anchor("sim", "SIM mẫu", "sim"), Anchor("phone", "Điện thoại mẫu", "device")]
WEEK = "2026-12-21"


def account(title, password=None, **more):
    """Mặc định không có vấn đề gì."""
    more = {"recovery": ("phone",), **more}
    return Account(id=title, title=title, password=STRONG.format(title) if password is None else password, **more)


def situation(*accounts):
    return Situation(accounts, ANCHORS, Checker())


def found(*accounts):
    return [(t.account_id, t.problem, t.score) for t in situation(*accounts).tasks()]


def test_no_problem_no_task():
    assert found(account("Tốt"), account("Rác", "123456", is_deleted=True)) == []


def test_weights_from_the_guide():
    assert found(account("A", second_factors=("sim",))) == [("A", "sim_only", 1), ("A", "no_backup_codes", 1)]
    assert found(account("A", second_factors=("sim", "phone"), has_backup_codes=True)) == []
    assert found(account("A", recovery=())) == [("A", "no_recovery", 2)]
    assert found(account("A", "matkhau123")) == [("A", "weak", 3)]
    assert found(account("B", STRONG), account("A", STRONG)) == [("A", "shared", 3), ("B", "shared", 3)]
    assert found(account("Chỉ Google", "", has_password=False, recovery=())) == []


def test_score_grows_with_what_would_be_lost():
    """Mất Gmail thì Shop mất hẳn, nên mọi vấn đề của Gmail nhân đôi. Game chỉ yếu đi nên không tính."""
    accounts = [account("Gmail"), account("Game", recovery=("Gmail",)),
                account("Shop", "", has_password=False, sign_in_with=("Gmail",), recovery=()),
                account("Yếu", "matkhau123")]
    assert found(*accounts) == [("Gmail", "no_2fa", 8), ("Yếu", "weak", 3)]


def test_reason_says_why():
    accounts = [account("Gmail", STRONG), account("B", STRONG), account("C", STRONG)]
    accounts += [account(f"Web {i}", recovery=("Gmail",)) for i in range(5)]
    now = situation(*accounts)
    assert now.reason(Task("Gmail", "shared")) == \
        "Gmail dùng chung mật khẩu với 2 nơi, và 5 tài khoản khác dựa vào nó."
    assert now.reason(Task("B", "shared")) == "B dùng chung mật khẩu với 2 nơi."
    for problem in weekly.WEIGHTS:
        assert "Gmail" in now.title(Task("Gmail", problem)) and "Gmail" in now.reason(Task("Gmail", problem))
        assert STRONG not in now.reason(Task("Gmail", problem))


@pytest.mark.parametrize("day, week", [("2026-12-24", "2026-12-21"), ("2026-12-27", "2026-12-21"),
                                       ("2026-12-28", "2026-12-28"), ("2027-01-01", "2026-12-28")])
def test_iso_week(day, week):
    assert weekly.monday(date.fromisoformat(day)) == week


def test_task_stays_the_same_all_week():
    weak = account("Yếu", "matkhau123")
    state, task = weekly.current({}, situation(weak), WEEK)
    assert task == Task("Yếu", "weak")
    worse = [weak, account("Gmail"), account("Shop", "", has_password=False, sign_in_with=("Gmail",), recovery=())]
    assert weekly.current(state, situation(*worse), WEEK) == (state, task)
    assert weekly.current(state, situation(*worse), "2026-12-28")[1] == Task("Gmail", "no_2fa")
    assert weekly.current(state, situation(worse[1]), WEEK)[1] is None  # tài khoản đó đã bị xóa


def test_nothing_more_this_week_after_closing():
    two = situation(account("A", "matkhau123"), account("B", "matkhau1234"))
    state, _ = weekly.current({}, two, WEEK)
    for closed in (weekly.close(state), weekly.snooze(state)):
        assert weekly.current(closed, two, WEEK) == (closed, None)


def test_snoozed_task_rests_for_four_weeks():
    one = situation(account("A", "matkhau123"))
    state = weekly.snooze(weekly.current({}, one, WEEK)[0])
    for week in ("2026-12-28", "2027-01-04", "2027-01-11", "2027-01-18"):
        state, task = weekly.current(state, one, week)
        assert task is None
    assert weekly.current(state, one, "2027-01-25")[1] == Task("A", "weak")


def test_state_is_encrypted_and_survives(tmp_path):
    vault = Vault.create(tmp_path / "vault.db", PASSWORD, [replace(account("Yếu", "matkhau123"), id="ma-1")])
    state = weekly.snooze(weekly.current({}, situation(*vault.accounts()), WEEK)[0])
    vault.set_weekly(state)
    vault.set_weekly(state)
    again = Vault(vault.path)
    again.unlock(PASSWORD)
    assert again.weekly() == state
    data = vault.path.read_bytes()
    assert b"snoozed" not in data and WEEK.encode() not in data and "Yếu".encode() not in data


# ---------------------------------------------------------------------------- thẻ

@pytest.fixture
def page(controller, monkeypatch):
    monkeypatch.setattr(weekly_card.weekly, "monday", lambda: "2026-12-28")
    page = unlock(controller)
    assert page.weekly.isHidden()  # kho trống thì không có việc gì
    page.vault.add_many([account("Yếu", "matkhau123"), account("Tốt")])
    page.load_data()
    return page


def test_card_shows_the_task(page):
    assert not page.weekly.isHidden()
    assert page.weekly.title.text() == "Đổi mật khẩu của Yếu" and "dễ đoán" in page.weekly.reason.text()
    assert page.vault.weekly()["task"] == ["Yếu", "weak"]


def test_done_without_updating_invites_to_update(page, monkeypatch):
    asked = []
    monkeypatch.setattr(dialogs, "choose", lambda parent, title, text, options: asked.append(text))
    page.weekly.btn_done.click()
    assert "dễ đoán" in asked[0] and not page.weekly.isHidden()


def test_done_with_an_update_closes_the_week(controller, page, monkeypatch):
    monkeypatch.setattr(dialogs, "choose", lambda *args: 0)

    def fake(dialog):
        dialog.password_input.setText(STRONG)
        dialog.save_data()
        return dialog.result()

    monkeypatch.setattr(AccountDialog, "exec", fake)
    page.weekly.btn_done.click()
    assert page.weekly.isHidden() and "Xong việc tuần này" in controller.window.status.text()
    assert page.vault.weekly()["closed"] is True


def test_fixed_elsewhere_then_done(page, monkeypatch):
    monkeypatch.setattr(dialogs, "choose", lambda *args: pytest.fail("không cần hỏi lại"))
    page.vault.save(replace(page.vault.get("Yếu"), password=STRONG))
    page.load_data()
    assert "đã xong" in page.weekly.reason.text()
    page.weekly.btn_done.click()
    assert page.weekly.isHidden()


def test_later(controller, page):
    page.weekly.btn_later.click()
    assert page.weekly.isHidden() and "Bốn tuần" in controller.window.status.text()
    assert page.vault.weekly()["snoozed"] == {"Yếu|weak": "2026-12-28"}


def test_link_problems_open_the_links_tab(page, monkeypatch):
    page.vault.save(account("Yếu", STRONG, recovery=()))
    monkeypatch.setattr(weekly_card.weekly, "monday", lambda: "2027-01-04")
    page.load_data()
    opened = []
    monkeypatch.setattr(dialogs, "choose", lambda *args: 0)
    monkeypatch.setattr(AccountDialog, "exec", lambda d: opened.append(d.tabs.currentWidget() is d.links_tab) or 0)
    page.weekly.btn_done.click()
    assert page.weekly.task.problem == "no_recovery" and opened == [True]


def test_locking_wipes_the_card(controller, page):
    controller.session.lock()
    assert page.weekly.title.text() == "" and page.weekly.reason.text() == ""
