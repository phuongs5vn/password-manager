"""Trang Bản đồ, phần Đường vào và điểm tựa."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractButton, QLabel

from app.ui.account_dialog import AccountDialog
from app.ui.links_form import AnchorsDialog, link_names
from app.ui.recycle_bin import RecycleBinDialog
from app.vault import Account, Anchor
from tests.conftest import unlock


@pytest.fixture
def window(controller):
    unlock(controller)
    controller.session.vault.add_many([
        Account(id="gmail", title="Gmail", username="a", password="1", second_factors=("sim",), recovery=("sim",)),
        Account(id="shop", title="Shop", username="b", has_password=False, sign_in_with=("gmail",)),
        Account(id="github", title="GitHub", username="c", password="3", second_factors=("phone",),
                recovery=("gmail",)),
        Account(id="xa", title="Chưa khai", username="d", password="4"),
        Account(id="thieu", title="Thiếu", username="e", has_password=False),
    ], anchors=[Anchor("sim", "SIM mẫu", "sim"), Anchor("phone", "Điện thoại mẫu", "device")])
    controller.window.vault_page.load_data()
    return controller.window


@pytest.fixture
def page(window):
    window.show_page(window.map_page)
    return window.map_page


def texts(widget):
    return [child.text() for child in widget.findChildren(QLabel)]


def groups(page):
    """Kết quả đọc từ danh sách chữ, không dùng sơ đồ."""
    found, current = {}, None
    for text in texts(page.results):
        if text.endswith(")") and "(" in text and "." not in text:
            current = found.setdefault(text.rsplit(" (", 1)[0], [])
        elif current is not None:
            current.append(text)
    return found


def chip(page, name):
    return next(b for b in page.chips.findChildren(QAbstractButton) if b.text() == name)


def test_choices_and_columns(page):
    names = [b.text() for b in page.chips.findChildren(QAbstractButton)]
    assert names == ["SIM mẫu", "Điện thoại mẫu", "Gmail"]
    assert page.columns == (["sim", "phone"], ["gmail"], ["xa", "github", "shop", "thieu"])
    assert set(page.graph.nodes) == {"sim", "phone", "gmail", "xa", "github", "shop", "thieu"}
    assert list(groups(page)) == ["Chưa đủ thông tin"]
    assert "chỉ đúng theo thông tin bạn đã khai" in page.note.text() and "1 tài khoản chưa khai" in page.note.text()


def test_losing_the_sim(page, qtbot):
    qtbot.mouseClick(chip(page, "SIM mẫu"), Qt.LeftButton)
    found = groups(page)
    assert found["Mất hẳn"][0::2] == ["Gmail", "Shop"]
    assert "Nên lưu mã dự phòng cho Gmail." in found["Mất hẳn"][1]
    assert found["Yếu đi"][0] == "GitHub" and "mất Gmail" in found["Yếu đi"][1]
    assert found["Không sao"] == ["Chưa khai"] and found["Chưa đủ thông tin"][0] == "Thiếu"
    assert chip(page, "SIM mẫu").isChecked()
    assert page.graph.nodes["shop"].state == "locked_out" and page.graph.nodes["sim"].state == "lost"


def test_picking_more_than_one_and_other_accounts(page, qtbot):
    page.toggle("phone")
    assert groups(page)["Phải khôi phục"][0] == "GitHub"
    assert "khôi phục qua Gmail" in groups(page)["Phải khôi phục"][1]
    page.toggle("gmail")
    assert groups(page)["Mất hẳn"][0::2] == ["GitHub", "Shop"]
    page.reset()
    page.others.choose("shop")
    qtbot.mouseClick(page.btn_other, Qt.LeftButton)
    assert page.lost == {"shop"} and chip(page, "Shop").isChecked()
    qtbot.mouseClick(chip(page, "Shop"), Qt.LeftButton)
    assert page.lost == set()


def test_clicking_the_diagram_is_the_same_as_choosing(window, page, qtbot):
    window.show()
    qtbot.waitExposed(window)
    node = page.graph.nodes["phone"]
    point = page.graph.mapFromScene(node.sceneBoundingRect().center())
    qtbot.mouseClick(page.graph.viewport(), Qt.LeftButton, pos=point)
    assert page.lost == {"phone"} and chip(page, "Điện thoại mẫu").isChecked()


def test_result_opens_the_links_tab_and_reloads(page, monkeypatch):
    page.toggle("sim")

    def fake(dialog):
        assert dialog.tabs.currentWidget() is dialog.links_tab and dialog.original.title == "Gmail"
        dialog.links_form.has_backup_codes.setChecked(True)
        dialog.save_data()
        return dialog.result()

    monkeypatch.setattr(AccountDialog, "exec", fake)
    next(b for b in page.results.findChildren(QAbstractButton) if "Gmail" in b.accessibleName()).click()
    assert "Mất hẳn" not in groups(page) and groups(page)["Yếu đi"][0] == "Gmail"


def test_locking_wipes_the_map(controller, page):
    page.toggle("sim")
    controller.session.lock()
    assert page.graph.nodes == {} and texts(page.results) == [] and page.others.count() == 0


def test_deleted_accounts_leave_the_map(window, page):
    page.toggle("gmail")
    window.vault.set_deleted("gmail", True)
    page.load()
    assert page.lost == set() and "gmail" not in page.graph.nodes
    assert groups(page)["Chưa đủ thông tin"][0::2] == ["Shop", "Thiếu"]


# --------------------------------------------------------------- khai Đường vào

def form(vault, account_id):
    return AccountDialog(vault, None, vault.get(account_id))


def options(picker):
    return [picker.dropdown.itemText(i) for i in range(picker.dropdown.count())]


def test_declaring_links(window):
    vault = window.vault
    dialog = form(vault, "xa")
    links = dialog.links_form
    assert "Chưa khai" not in options(links.sign_in_with)  # không tự dựa vào chính mình
    assert "SIM mẫu" not in options(links.sign_in_with) and "SIM mẫu" in options(links.second_factors)
    for picker, name in ((links.second_factors, "SIM mẫu"), (links.second_factors, "Gmail"), (links.recovery, "Gmail")):
        picker.dropdown.setCurrentText(name)
        picker.btn_add.click()
        assert name not in options(picker)
    chip = next(b for b in links.second_factors.chips.findChildren(QAbstractButton) if "SIM" in b.text())
    chip.click()
    links.has_backup_codes.setChecked(True)
    dialog.save_data()
    saved = vault.get("xa")
    assert (saved.second_factors, saved.recovery, saved.has_backup_codes) == (("gmail",), ("gmail",), True)
    before = vault.get("xa")
    form(vault, "xa").save_data()
    assert vault.get("xa") == before


def test_password_is_optional_only_without_password_login(window, messages):
    vault = window.vault
    dialog = AccountDialog(vault, None)
    dialog.title_input.setText("Chỉ dùng Google")
    dialog.save_data()
    assert "Cần có mật khẩu" in messages[-1][1] and len(vault.accounts()) == 5
    dialog.links_form.has_password.setChecked(False)
    dialog.save_data()
    assert len(vault.accounts()) == 6


def test_names_tell_twins_and_trash_apart(window):
    window.vault.add_many([Account(id="g2", title="Gmail", username="phu", password="x", is_deleted=True)])
    names = link_names(window.vault)
    assert names["gmail"] == "Gmail (a)" and names["g2"] == "Gmail (phu) (thùng rác)" and names["shop"] == "Shop"


def test_anchor_dialog(window, messages):
    vault = window.vault
    dialog = AnchorsDialog(vault)
    dialog.add()
    assert messages[-1][0] == "Thiếu tên"
    dialog.name_input.setText("Máy tính bảng")
    dialog.kind_input.choose("device")
    dialog.add()
    assert [a.name for a in vault.anchors()] == ["SIM mẫu", "Máy tính bảng", "Điện thoại mẫu"]
    dialog.name_input.setText("Máy tính bảng")
    dialog.add()
    assert messages[-1][0] == "Đã có rồi" and len(vault.anchors()) == 3

    dialog.list.setCurrentRow(0)
    dialog.name_input.setText("SIM mới")
    dialog.rename()
    assert vault.anchors()[0] == Anchor("sim", "SIM mới", "sim")

    dialog.list.setCurrentRow(0)
    messages.answer = False
    dialog.delete()
    assert "1 tài khoản khác có Đường vào trỏ tới" in messages[-1][1] and "Gmail" in messages[-1][1]
    assert len(vault.anchors()) == 3 and vault.get("gmail").recovery == ("sim",)
    messages.answer = True
    dialog.delete()
    assert len(vault.anchors()) == 2 and vault.get("gmail").recovery == ()


@pytest.mark.parametrize("empty_all", [True, False])
def test_deleting_for_good_warns_about_links(window, messages, empty_all):
    window.vault.set_deleted("gmail", True)
    dialog = RecycleBinDialog(window.vault)
    dialog.table.setCurrentCell(0, 1)
    (dialog.empty_bin if empty_all else dialog.delete_permanently)()
    assert "2 tài khoản khác" in messages[-1][1] and "Shop, GitHub" in messages[-1][1]
    assert window.vault.get("shop").sign_in_with == ()
