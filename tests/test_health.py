import secrets
import string

import pytest
from PySide6.QtWidgets import QAbstractButton, QLabel

from app.health import Checker, shared
from app.ui.account_dialog import AccountDialog
from app.vault import Account
from tests.conftest import unlock


def account(title, password, **more):
    return Account(id=title, title=title, password=password, **more)


def test_shared_passwords_are_grouped():
    accounts = [account("B", "chung-1"), account("a", "chung-1"), account("c", "rieng"), account("d", "chung-2"),
                account("e", "chung-2"), account("f", "chung-2"), account("g", "chung-2", is_deleted=True),
                account("rỗng 1", ""), account("rỗng 2", "")]
    assert [[a.title for a in group] for group in shared(accounts)] == [["d", "e", "f"], ["a", "B"]]
    assert shared([account("x", "chung", is_deleted=True), account("y", "chung")]) == []


@pytest.mark.parametrize("password, weak", [
    ("123456", True), ("matkhau123", True), ("P@ssw0rd", True), ("k7#Vq9!mXz2$Lp", False),
    ("ngựa đúng pin ghim tường", False)])
def test_weak_passwords(password, weak):
    assert bool(Checker().weak([account("Trang", password)])) is weak


def test_name_and_username_make_a_password_weaker():
    for title, username, password in (("Cây cảnh Việt", "x", "caycanhviet"), ("Khác", "tuanvuong.bmt@example.com", "tuanvuong.bmt")):
        inside, outside = account(title, password, username=username), account("Khác", password, username="lan")
        assert Checker().score(inside) <= 1 < Checker().score(outside)


@pytest.mark.parametrize("length", [72, 73, 200])
def test_long_passwords_do_not_crash(length):
    long = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(length))
    assert Checker().score(account("Dài", long)) == 4
    assert Checker().score(account("Lặp", "a" * length)) <= 2


def test_trash_and_empty_passwords_are_skipped():
    assert Checker().weak([account("rác", "123456", is_deleted=True), account("rỗng", "")]) == []


# -------------------------------------------------------------------------- trang

@pytest.fixture
def page(controller):
    unlock(controller)
    controller.session.vault.add_many([
        account("Gmail", "chung-BiMat-91!x", username="an@example.com"),
        account("Diễn đàn", "chung-BiMat-91!x"),
        account("Game", "matkhau123"),
        account("Tốt", "k7#Vq9!mXz2$Lp"),
        account("Rác", "matkhau123", is_deleted=True)])
    controller.window.show_page(controller.window.health_page)
    return controller.window.health_page


def texts(page):
    return [child.text() for child in page.results.findChildren(QLabel)]


def test_page_lists_problems_without_any_password(page):
    found = texts(page)
    assert "Mật khẩu trùng (2)" in found and "Mật khẩu yếu (1)" in found
    assert found.index("Diễn đàn") < found.index("Gmail") < found.index("Game")
    assert "Tốt" not in found and "Rác" not in found
    everything = " ".join(found + [w.toolTip() + w.accessibleName() for w in page.findChildren(QAbstractButton)])
    assert "chung-BiMat" not in everything and "matkhau123" not in everything
    assert "4 mật khẩu" in page.note.text()


def test_every_row_opens_the_editor(page, monkeypatch):
    def fake(dialog):
        dialog.password_input.setText("Zq8!" + dialog.original.title + "#rT5v&Lw")
        dialog.save_data()
        return dialog.result()

    monkeypatch.setattr(AccountDialog, "exec", fake)
    for title in ("Gmail", "Game"):
        next(b for b in page.results.findChildren(QAbstractButton) if b.accessibleName() == f"Sửa {title}").click()
    assert texts(page) == ["Không thấy mật khẩu nào trùng hay yếu."]


def test_locking_forgets_scores(controller, page):
    assert page.checker._scores
    controller.session.lock()
    assert page.checker._scores == {} and texts(page) == []
