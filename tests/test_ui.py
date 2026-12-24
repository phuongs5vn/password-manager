"""Giao diện: hai theme, bàn phím, và chữ không bị cắt ở cỡ cửa sổ nhỏ."""
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFontInfo, QImage, QRawFont
from PySide6.QtWidgets import (QAbstractButton, QAbstractScrollArea, QApplication, QCheckBox, QDialog, QLabel,
                               QLineEdit, QTabBar, QWidget)

from app import paths
from app.ui import theme
from app.ui.account_dialog import AccountDialog
from app.ui.data_tab import BackupPasswordDialog
from app.ui.generator_dialog import PasswordGeneratorDialog
from app.ui.journal_tab import EntryDialog
from app.ui.login import LoginView, WelcomeView
from app.ui.migration_dialog import MigrationDialog
from app.typist import Target
from app.ui.chooser import Chooser
from app.ui.links_form import AnchorsDialog
from app.ui.password_form import ChangePasswordDialog
from app.ui.recycle_bin import RecycleBinDialog
from app.vault import Account, Anchor, Entry
from app.windows import Window

from tests.conftest import unlock

SMALL = (900, 600)


@pytest.fixture(autouse=True)
def back_to_dark():
    yield
    theme.apply("dark")


@pytest.fixture
def window(controller):
    unlock(controller)
    vault = controller.session.vault
    for title, category in (("Gmail chính", "Email"), ("Ngân hàng Mẫu", "Bank"), ("GitHub", "Work"),
                            ("Facebook", "Social"), ("Steam", "Game"), ("Trường", "Study")):
        vault.save(Account(title=title, username="ten.dang.nhap@example.com", password="Giả-1", category=category))
    sim = vault.save_anchor(Anchor(name="SIM có cái tên khá dài để thử")).id
    [mail] = [a for a in vault.accounts() if a.title == "Gmail chính"]
    vault.save(replace(mail, second_factors=(sim,), recovery=(sim,)))
    [game] = [a for a in vault.accounts() if a.title == "Steam"]
    vault.save(replace(game, has_password=False, sign_in_with=(mail.id,)))
    controller.window.map_page.lost = {sim}
    controller.window.vault_page.load_data()
    controller.window.resize(*SMALL)
    return controller.window


def all_dialogs(controller, tmp_path):
    vault = controller.session.vault
    return [AccountDialog(vault, None), AccountDialog(vault, None, vault.accounts()[0]),
            PasswordGeneratorDialog(None), RecycleBinDialog(vault), ChangePasswordDialog(vault),
            BackupPasswordDialog(), MigrationDialog(tmp_path / "cu.db", tmp_path / "moi.db"),
            chooser(vault.accounts()), chooser([]), AnchorsDialog(vault), entry_dialog(vault)]


def entry_dialog(vault):
    dialog = EntryDialog(vault, Entry(account_id=vault.accounts()[0].id))
    dialog.has_photo = True
    dialog._show(QImage(1600, 1200, QImage.Format_RGB32))
    dialog._update()
    return dialog


def chooser(found):
    title = "Tiêu đề rất dài của một trang đăng nhập nào đó " * 4
    return Chooser(found, found, Target(Window(1, title, 1), "phanmem.exe"))


def screens(controller, window, tmp_path):
    """Lần lượt mọi màn hình của app, kể cả từng thẻ trong Cài đặt."""
    for index in range(window.stack.count()):
        window.show_page(window.stack.widget(index))
        tabs = getattr(window.stack.widget(index), "tabs", None)
        for tab in range(tabs.count() if tabs else 1):
            if tabs:
                tabs.setCurrentIndex(tab)
            yield window
    for dialog in all_dialogs(controller, tmp_path):
        dialog.show()
        tabs = getattr(dialog, "tabs", None)
        for tab in range(tabs.count() if tabs else 1):
            if tabs:
                tabs.setCurrentIndex(tab)
            yield dialog
        dialog.close()
        dialog.deleteLater()


def test_fonts_are_bundled_with_their_licences(qapp):
    for family, weight in (("Playfair Display", 900), ("Playfair Display", 700), ("Be Vietnam Pro", 400),
                           ("JetBrains Mono", 500)):
        font = theme.mono_font()
        font.setFamily(family)
        font.setWeight(font.Weight(weight))
        info = QFontInfo(font)
        assert (info.family(), info.weight()) == (family, weight)
        assert all(QRawFont.fromFont(font).supportsCharacter(ord(char)) for char in "ữẶđ")
    names = {path.name.split("_")[0].split("-")[0] for path in paths.asset("fonts").iterdir()}
    assert len(names) == 3 == len(list(paths.asset("fonts").glob("*LICENSE.txt")))


def test_styles_live_in_one_place():
    found = [path.name for path in Path(theme.__file__).parent.glob("*.py")
             if ".setStyleSheet(" in path.read_text(encoding="utf-8")]
    assert found == ["theme.py"]


def _brightness(widget, point):
    return widget.grab().toImage().pixelColor(point).lightness()


@pytest.mark.parametrize("name, dark", [("dark", True), ("light", False)])
def test_theme_reaches_every_screen(controller, window, qtbot, tmp_path, name, dark):
    """Góc của mọi màn hình là màu nền, và chữ tương phản rõ với nó."""
    theme.apply(name)
    for screen in screens(controller, window, tmp_path):
        qtbot.waitExposed(screen)
        background = _brightness(screen, QPoint(3, screen.height() - 3))
        assert (background < 60) if dark else (background > 190), type(screen).__name__
        for child in screen.findChildren(QWidget):
            if child.isVisible() and isinstance(child, (QLabel, QLineEdit, QCheckBox)) and \
                    child.property("role") not in ("seal", "bigseal"):
                color = child.palette().color(child.foregroundRole()).lightness()
                assert (color > 100) if dark else (color < 130), (type(screen).__name__, child.objectName())


def test_theme_changes_without_restarting(controller, window):
    page = window.settings_page
    window.show_page(page)
    assert _brightness(window, QPoint(3, 3)) < 60
    page.theme_combo.choose("light")
    page.save_settings()
    assert _brightness(window, QPoint(3, 3)) > 190
    assert window.vault.get_pref("theme") == "light"
    controller.session.lock()
    assert _brightness(controller.login, QPoint(3, 3)) > 190


def _clipped(screen):
    """Các nút và nhãn không đủ chỗ cho chữ của mình, hoặc nằm lọt ra ngoài cửa sổ."""
    for child in screen.findChildren(QWidget):
        if not child.isVisible() or not isinstance(child, (QAbstractButton, QLabel, QTabBar)):
            continue
        scrolled = any(isinstance(p, QAbstractScrollArea) for p in _parents(child))
        need = child.minimumSizeHint() if isinstance(child, QLabel) and child.wordWrap() else child.sizeHint()
        where = child.mapTo(screen, QPoint(0, 0))
        text = getattr(child, "text", lambda: "tab")()
        if child.width() < need.width() - 1 or child.height() < min(need.height(), 16) - 1:
            yield f"{text!r} cần {need.width()}x{need.height()}, có {child.width()}x{child.height()}"
        elif isinstance(child, QLabel) and child.wordWrap() and child.height() < child.heightForWidth(child.width()) - 1:
            yield f"{text!r} thiếu chiều cao"
        elif where.x() < 0 or where.x() + child.width() > screen.width() or \
                (not scrolled and where.y() + child.height() > screen.height()):
            yield f"{text!r} nằm ngoài cửa sổ"


def _parents(widget):
    while widget.parentWidget() is not None:
        widget = widget.parentWidget()
        yield widget


def test_nothing_is_cut_off_at_900_by_600(controller, window, qtbot, tmp_path):
    window.say("Có 3 bản ghi bị hỏng nên không đọc được. App giữ nguyên chúng trong file kho. "
               "Hãy khôi phục từ bản sao lưu nếu thiếu tài khoản.")
    problems = {}
    for screen in screens(controller, window, tmp_path):
        QApplication.processEvents()
        assert screen.width() <= SMALL[0], type(screen).__name__
        found = list(_clipped(screen))
        if found:
            problems.setdefault(type(screen).__name__, []).extend(found)
    assert problems == {}


@pytest.mark.parametrize("with_old_vault", [False, True])
def test_lock_and_welcome_screens_fit(controller, qtbot, tmp_path, with_old_vault):
    if with_old_vault:
        from tests.test_legacy import OldVault
        OldVault(tmp_path / "app" / "vault.db").build()
    for view in (LoginView(controller.session, "Đã dừng tự điền vì app đã khóa."), WelcomeView(controller.session)):
        qtbot.addWidget(view)
        view.resize(*SMALL)
        view.show()
        QApplication.processEvents()
        assert list(_clipped(view)) == []


def _tab_stops(screen):
    """Các chỗ dừng khi bấm Tab liên tục, đi hết một vòng."""
    screen.activateWindow()
    start = screen.focusWidget() or screen
    stops, current = [], start
    for _ in range(5000):
        current = current.nextInFocusChain()
        if current is start:
            break
        if current.isVisible() and current.isEnabled() and current.focusPolicy() & Qt.TabFocus:
            stops.append(current)
    return stops


def test_every_control_can_be_reached_with_tab(controller, window, tmp_path):
    for screen in screens(controller, window, tmp_path):
        chain = set(_tab_stops(screen)) | {screen.focusWidget()}
        for child in screen.findChildren(QAbstractButton) + screen.findChildren(QLineEdit):
            owner = child.parentWidget()
            if child.isVisible() and child.isEnabled() and not isinstance(owner, QTabBar) and \
                    child.objectName() != "qt_spinbox_lineedit" and child.focusProxy() is None and \
                    type(owner).__name__ != "HotkeyEdit":
                assert child in chain, (type(screen).__name__, child.text())


def test_tab_leaves_the_table_and_the_hotkey_field(window, qtbot):
    page = window.vault_page
    page.table.setFocus()
    qtbot.keyClick(page.table, Qt.Key_Tab)
    assert window.focusWidget() is not page.table
    window.show_page(window.settings_page)
    window.settings_page.tabs.setCurrentIndex(1)
    field = window.settings_page.hotkey_input
    field.setFocus()
    qtbot.keyClick(QApplication.focusWidget() or field, Qt.Key_Tab)
    assert window.focusWidget() is not field
    assert field.keySequence().toString() == "Ctrl+Shift+A"


def test_focus_is_visible(window, qtbot):
    """Ô đang chọn phải trông khác lúc không chọn, với mọi loại nút."""
    page = window.vault_page
    for widget in (page.btn_add, page.btn_edit, page.btn_delete, page.search_bar, window.btn_lock,
                   page.chip_group.buttons[0], page.chip_group.buttons[1], window.nav.buttons[0]):
        window.settings_page.setFocus()
        window.focusWidget().clearFocus()
        before = widget.grab().toImage()
        widget.setFocus()
        assert widget.grab().toImage() != before, widget


def test_keyboard_shortcuts(controller, window, qtbot, monkeypatch):
    opened = []
    monkeypatch.setattr(AccountDialog, "exec", lambda dialog: opened.append(dialog.original.title) or QDialog.Rejected)
    window.show_page(window.settings_page)
    qtbot.keyClick(window, Qt.Key_K, Qt.ControlModifier)
    assert window.stack.currentWidget() is window.vault_page
    assert window.focusWidget() is window.vault_page.search_bar
    window.vault_page.table.setCurrentCell(0, 1)
    qtbot.keyClick(window.vault_page.table, Qt.Key_Return)
    assert opened == ["Facebook"]


def test_category_chips(window, qtbot):
    page = window.vault_page
    assert [chip.text() for chip in page.chip_group.buttons] == [
        "Tất cả", "Mạng xã hội", "Email", "Game", "Ngân hàng", "Công việc", "Học tập"]
    qtbot.mouseClick(page.chip_group.buttons[4], Qt.LeftButton)
    assert page.table.rowCount() == 1 and page.table.item(0, 1).text() == "Ngân hàng Mẫu"
    page.search_bar.setText("gmail")
    assert page.table.rowCount() == 0
    page.search_bar.clear()
    page.vault.set_deleted(page.table.item(0, 0).text(), True)  # hết tài khoản trong danh mục đang lọc
    page.load_data()
    assert page.category is None and page.table.rowCount() == 5


def test_hotkey_is_released_only_while_editing_it(controller, window):
    field = window.settings_page.hotkey_input
    assert len(controller.hotkey._api.active) == 1
    field.editing.emit(True)
    assert controller.hotkey._api.active == []
    field.editing.emit(False)
    assert len(controller.hotkey._api.active) == 1


def test_navigation_fits_at_the_smallest_size(window):
    window.show()
    window.resize(10, 10)
    QApplication.processEvents()
    assert window.width() <= SMALL[0] and list(_clipped(window)) == []


def test_the_window_stays_where_it_was_after_locking(controller, window):
    window.setGeometry(20, 30, 760, 560)
    controller.session.lock()
    assert controller.login.geometry() == window.geometry()


@pytest.mark.skipif(os.environ.get("QT_SCALE_FACTOR") == "1.5", reason="đang chạy ở mức 150%")
def test_everything_also_fits_at_150_percent():
    """Mức phóng chỉ đặt được trước khi Qt khởi động, nên chạy lại các test trên trong tiến trình khác."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", __file__, "-k", "cut_off or screens_fit"],
        env={**os.environ, "QT_SCALE_FACTOR": "1.5", "PYTHONUTF8": "1"}, cwd=Path(__file__).parent.parent,
        capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stdout[-2000:]
