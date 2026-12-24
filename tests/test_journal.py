"""Nhật ký và ảnh: xử lý ảnh, mã hóa trong kho, sao lưu, và màn hình."""
import json
import os
import re
import struct
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QFileDialog

from app import backup
from app.ui import journal_tab, photos
from app.ui.account_dialog import AccountDialog
from app.ui.journal_tab import EntryDialog, JournalTab, PhotoView
from app.ui.recycle_bin import RecycleBinDialog
from app.vault import Account, Anchor, Entry, Vault, VaultError, VaultLocked
from tests.conftest import PASSWORD, unlock

SECRET = "mật khẩu sao lưu giả"
JPEG = b"\xff\xd8\xff"


def picture(width, height, left="red", right="blue"):
    """Nửa trái một màu, nửa phải một màu, để thấy được ảnh có bị xoay không."""
    image = QImage(width, height, QImage.Format_RGB32)
    image.fill(QColor(right))
    painter = QPainter(image)
    painter.fillRect(0, 0, width // 2, height, QColor(left))
    painter.end()
    return image


def jpeg(image):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "JPEG", 90)
    return bytes(data)


def with_exif(data, orientation):
    """Gắn EXIF có hướng xoay và vị trí GPS giả vào một file JPEG."""
    gps_at = 8 + 2 + 2 * 12 + 4
    latitude_at = gps_at + 2 + 2 * 12 + 4
    tiff = b"II*\0" + struct.pack("<I", 8)
    tiff += struct.pack("<H", 2) + struct.pack("<HHIHH", 0x0112, 3, 1, orientation, 0)
    tiff += struct.pack("<HHII", 0x8825, 4, 1, gps_at) + struct.pack("<I", 0)
    tiff += struct.pack("<H", 2) + struct.pack("<HHI4s", 1, 2, 2, b"N\0\0\0")
    tiff += struct.pack("<HHII", 2, 5, 3, latitude_at) + struct.pack("<I", 0)
    tiff += struct.pack("<6I", 12, 1, 34, 1, 5678, 100) + b"GPS-BI-MAT"
    segment = b"Exif\0\0" + tiff
    return data[:2] + b"\xff\xe1" + struct.pack(">H", len(segment) + 2) + segment + data[2:]


@pytest.fixture
def photo_file(tmp_path):
    path = tmp_path / "anh.jpg"
    path.write_bytes(jpeg(picture(400, 200)))
    return path


# ------------------------------------------------------------------------------ ảnh

@pytest.mark.parametrize("size, expected", [((3000, 1500), (1600, 800)), ((1000, 5000), (320, 1600)),
                                            ((400, 200), (400, 200))])
def test_photos_are_shrunk_but_never_enlarged(tmp_path, size, expected):
    (tmp_path / "a.jpg").write_bytes(jpeg(picture(*size)))
    data = photos.prepare(str(tmp_path / "a.jpg"))
    image = photos.load(data)
    assert data.startswith(JPEG) and (image.width(), image.height()) == expected


def test_photo_is_turned_the_right_way_and_loses_its_location(tmp_path):
    original = with_exif(jpeg(picture(400, 200)), orientation=6)  # 6: phải xoay 90 độ theo chiều kim đồng hồ
    (tmp_path / "a.jpg").write_bytes(original)
    assert b"GPS-BI-MAT" in original
    data = photos.prepare(str(tmp_path / "a.jpg"))
    image = photos.load(data)
    assert (image.width(), image.height()) == (200, 400)
    assert image.pixelColor(100, 50).red() > 200 and image.pixelColor(100, 350).blue() > 200
    assert b"Exif" not in data and b"GPS" not in data


def test_transparent_png_and_wrong_extension(tmp_path):
    image = QImage(50, 50, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    image.setText("Location", "GPS-BI-MAT")
    image.save(str(tmp_path / "a.png"), "PNG")
    os.rename(tmp_path / "a.png", tmp_path / "a.jpg")
    data = photos.prepare(str(tmp_path / "a.jpg"))
    assert data.startswith(JPEG) and b"GPS-BI-MAT" not in data
    assert photos.load(data).pixelColor(25, 25).lightness() > 250


def test_files_that_are_not_photos(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"khong phai anh")
    for name in ("a.jpg", "khong-co.jpg"):
        with pytest.raises(photos.PhotoError):
            photos.prepare(str(tmp_path / name))


# ------------------------------------------------------------------------- trong kho

@pytest.fixture
def vault(tmp_path):
    return Vault.create(tmp_path / "kho" / "vault.db", PASSWORD, [
        Account(id="mail", title="Mail mẫu", password="1", founded_on="2015-06-01"),
        Account(id="game", title="Game mẫu", password="2")])


@pytest.fixture
def photo(photo_file):
    return photos.prepare(str(photo_file))


def reopen(vault):
    again = Vault(vault.path)
    again.unlock(PASSWORD)
    return again


def kinds(vault):
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(vault.path)) as conn:
        return sorted(row[0] for row in conn.execute("SELECT kind FROM records WHERE kind IN ('journal', 'image')"))


def test_entries_and_photos_survive_and_are_unreadable(vault, photo):
    vault.save_entry(Entry(account_id="mail", date="2020-02-03", text="Ngày đầu tiên"))
    saved = vault.save_entry(Entry(account_id="mail", date="2024-05-06", text="Có ảnh"), photo)
    again = reopen(vault)
    assert [(e.date, e.text) for e in again.journal("mail")] == [("2024-05-06", "Có ảnh"), ("2020-02-03", "Ngày đầu tiên")]
    assert again.journal("game") == [] and again.get("mail").founded_on == "2015-06-01"
    assert again.image(saved.image) == photo
    data = vault.path.read_bytes()
    for text in ("Ngày đầu tiên", "Có ảnh", "2020-02-03", "2015-06-01"):
        assert text.encode() not in data
    assert JPEG not in data and photo[200:260] not in data


def test_no_decrypted_photo_on_disk_or_kept_in_memory(vault, photo):
    vault.save_entry(Entry(account_id="mail", date="2020-01-01", text="x"), photo)
    again = reopen(vault)
    assert photo not in [value for value in vars(again).values()] and "JFIF" not in repr(vars(again))
    assert os.listdir(vault.path.parent) == ["vault.db"]


def test_changing_and_removing_photos_leaves_nothing_behind(vault, photo, tmp_path):
    (tmp_path / "b.jpg").write_bytes(jpeg(picture(100, 100, "green", "yellow")))
    second = photos.prepare(str(tmp_path / "b.jpg"))
    entry = vault.save_entry(Entry(account_id="mail", date="2020-01-01", text="x"), photo)
    changed = vault.save_entry(replace(entry, text="y"), second)
    assert vault.image(changed.image) == second and kinds(vault) == ["image", "journal"]
    same = vault.save_entry(replace(changed, text="z"))
    assert vault.image(same.image) == second
    vault.save_entry(replace(same, image=""))
    assert kinds(vault) == ["journal"]
    vault.delete_entry(entry.id)
    assert kinds(vault) == [] and reopen(vault).journal("mail") == []


def test_deleting_an_account_takes_its_journal(vault, photo):
    for account in ("mail", "mail", "game"):
        vault.save_entry(Entry(account_id=account, date="2020-01-01", text=account), photo)
    assert vault.journal_size(["mail"]) == (2, 2)
    vault.set_deleted("mail", True)
    assert len(vault.journal("mail")) == 2  # trong thùng rác thì vẫn còn
    vault.empty_trash()
    assert kinds(vault) == ["image", "journal"] and [e.text for e in reopen(vault).journal("game")] == ["game"]


def test_locked_vault_gives_nothing(vault, photo):
    entry = vault.save_entry(Entry(account_id="mail", date="2020-01-01", text="x"), photo)
    vault.lock()
    for action in (lambda: vault.journal("mail"), lambda: vault.image(entry.image), lambda: vault.save_entry(entry)):
        with pytest.raises(VaultLocked):
            action()


def damage(vault, image_id):
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(vault.path)) as conn, conn:
        conn.execute("UPDATE records SET blob = zeroblob(500) WHERE id = ?", (image_id,))


def test_damaged_photo_is_reported_and_does_not_block_the_rest(vault, photo, tmp_path):
    good = vault.save_entry(Entry(account_id="mail", date="2020-01-01", text="tốt"), photo)
    bad = vault.save_entry(Entry(account_id="mail", date="2021-01-01", text="hỏng"), photo)
    damage(vault, bad.image)
    again = reopen(vault)
    assert again.image(good.image) == photo
    with pytest.raises(VaultError, match="ảnh"):
        again.image(bad.image)
    done = backup.write_backup(again, tmp_path / "luu.pmbackup", SECRET)
    assert (done.accounts, done.photos, done.broken_photos) == (2, 1, 1)
    entries = backup.read_file(tmp_path / "luu.pmbackup", SECRET).journal
    assert {e.text: bool(e.image) for e in entries} == {"tốt": True, "hỏng": False}


# -------------------------------------------------------------------- sao lưu và nhập

@pytest.fixture
def full(vault, photo):
    vault.save_entry(Entry(account_id="mail", date="2020-01-01", text="Có chữ và ảnh"), photo)
    vault.save_entry(Entry(account_id="mail", date="2021-01-01", text="Chỉ có chữ"))
    vault.save_entry(Entry(account_id="game", date="2022-01-01"), photo)
    return vault


def journal(vault):
    names = {a.id: a.title for a in vault.all_accounts()}
    return sorted((names[a.id], e.date, e.text, vault.image(e.image) if e.image else None)
                  for a in vault.all_accounts() for e in vault.journal(a.id))


def test_backup_carries_text_and_photos(full, tmp_path):
    done = backup.write_backup(full, tmp_path / "luu.pmbackup", SECRET)
    assert (done.accounts, done.entries, done.photos, done.broken_photos) == (2, 3, 2, 0)
    raw = (tmp_path / "luu.pmbackup").read_text(encoding="utf-8")
    assert "Có chữ" not in raw and "image" not in raw
    other = Vault.create(tmp_path / "khac.db", PASSWORD)
    backup.apply_import(other, backup.read_file(tmp_path / "luu.pmbackup", SECRET), False)
    assert journal(reopen(other)) == journal(full) and other.get("mail").founded_on == "2015-06-01"


def test_json_has_text_only(full, tmp_path):
    backup.export_json(full, tmp_path / "xuat.json")
    content = json.loads((tmp_path / "xuat.json").read_text(encoding="utf-8"))
    assert sorted(e["text"] for e in content["journal"]) == ["Chỉ có chữ", "Có chữ và ảnh"]
    assert "image" not in json.dumps(content)
    other = Vault.create(tmp_path / "khac.db", PASSWORD)
    backup.apply_import(other, backup.read_file(tmp_path / "xuat.json"), False)
    assert journal(other) == [("Mail mẫu", "2020-01-01", "Có chữ và ảnh", None), ("Mail mẫu", "2021-01-01", "Chỉ có chữ", None)]


def test_importing_again_adds_nothing_twice(full, tmp_path):
    before = journal(full)
    backup.write_backup(full, tmp_path / "luu.pmbackup", SECRET)
    backup.export_json(full, tmp_path / "xuat.json")
    for name, password in (("luu.pmbackup", SECRET), ("xuat.json", None)):
        backup.apply_import(full, backup.read_file(tmp_path / name, password), False)
        assert journal(full) == before


def test_skipped_account_still_gets_its_missing_entries(full, tmp_path):
    backup.write_backup(full, tmp_path / "luu.pmbackup", SECRET)
    before = journal(full)
    [game] = full.journal("game")
    full.delete_entry(game.id)
    full.save_entry(Entry(account_id="game", date="2023-01-01", text="mới"))
    backup.apply_import(full, backup.read_file(tmp_path / "luu.pmbackup", SECRET), False)
    assert journal(full) == sorted([*before, ("Game mẫu", "2023-01-01", "mới", None)], key=lambda row: row[:3])
    assert len(full.all_accounts()) == 2


def test_importing_brings_back_a_damaged_photo(full, photo, tmp_path):
    backup.write_backup(full, tmp_path / "luu.pmbackup", SECRET)
    [game] = full.journal("game")
    damage(full, game.image)
    backup.apply_import(full, backup.read_file(tmp_path / "luu.pmbackup", SECRET), False)
    found = [e for e in full.journal("game") if e.image != game.image]
    assert len(full.journal("game")) == 2 and full.image(found[0].image) == photo


def test_keeping_both_gives_the_copy_its_own_journal(full, tmp_path):
    backup.write_backup(full, tmp_path / "luu.pmbackup", SECRET)
    backup.apply_import(full, backup.read_file(tmp_path / "luu.pmbackup", SECRET), True)
    assert len(full.all_accounts()) == 4 and len(journal(full)) == 6
    full.delete("mail")
    assert len(journal(full)) == 4 and all(row[3] for row in journal(full) if row[1] != "2021-01-01")


def test_ids_in_a_file_never_overwrite_other_records(full, photo):
    """Mọi loại bản ghi dùng chung một cột id, nên mục nhật ký trùng id với tài khoản sẽ đè mất tài khoản."""
    full.set_settings(autofill_delay=2)
    full.set_weekly({"week": "2026-12-21", "task": None, "closed": False, "snoozed": {}})
    anchor = full.save_anchor(Anchor(name="SIM mẫu"))
    [game] = full.journal("game")
    before = journal(full)
    others = [anchor.id, full._settings_id, full._weekly_id, game.id, game.image]
    accounts = [Account(id=other, title=f"Mới {n}", password="x") for n, other in enumerate(others)]
    entries = [Entry(id=other, account_id=accounts[0].id, date="2020-01-01", text=f"đè {n}", image=other)
               for n, other in enumerate(["mail", "game", *others])]
    backup.apply_import(full, backup.Imported(accounts, {}, [Anchor("mail", "SIM khác")], entries,
                                              {e.image: photo for e in entries}), False)
    again = reopen(full)
    assert again.damaged == 0 and len(again.accounts()) == 2 + len(accounts)
    assert again.get("mail").title == "Mail mẫu" and again.setting("autofill_delay") == 2
    assert again.weekly()["week"] == "2026-12-21" and {a.name for a in again.anchors()} == {"SIM mẫu", "SIM khác"}
    assert [row for row in journal(again) if row[0] != "Mới 0"] == before and len(journal(again)) == 3 + len(entries)


@pytest.mark.parametrize("entry", [{"account": "a"}, {"account": "a", "date": "hôm qua", "text": "x"},
                                   {"account": 1, "date": "2020-01-01", "text": "x"}, "chuỗi",
                                   {"account": "không có trong file", "date": "2020-01-01", "text": "x"}])
def test_broken_journal_in_a_file_is_refused(tmp_path, entry):
    path = tmp_path / "hong.json"
    path.write_text(json.dumps({"format": "password-manager-json", "version": 2, "journal": [entry],
                                "accounts": [{"id": "a", "title": "a", "password": "b"}]}), encoding="utf-8")
    with pytest.raises(VaultError, match="nhật ký"):
        backup.read_file(path)


# -------------------------------------------------------------------------- màn hình

@pytest.fixture
def tab(controller, qtbot):
    unlock(controller)
    controller.session.vault.add_many([Account(id="mail", title="Mail mẫu", password="1")])
    tab = JournalTab(controller.session.vault, controller.session.vault.get("mail"))
    qtbot.addWidget(tab)
    return tab


def choose(monkeypatch, path):
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), ""))


def test_writing_editing_and_deleting(tab, monkeypatch, messages, photo_file):
    dialog = EntryDialog(tab.vault, Entry(account_id="mail"))
    dialog.save()
    assert messages[-1][0] == "Mục này đang trống" and tab.vault.journal("mail") == []
    choose(monkeypatch, photo_file)
    dialog.choose_photo()
    dialog.text_input.setPlainText("Dòng đầu\ndòng hai")
    dialog.date_input.setDate(dialog.date_input.date().fromString("2019-08-07", Qt.ISODate))
    dialog.save()
    [entry] = tab.vault.journal("mail")
    assert (entry.date, entry.text, bool(entry.image)) == ("2019-08-07", "Dòng đầu\ndòng hai", True)
    tab.load()
    assert tab.list.item(0).text() == "07/08/2019  ·  có ảnh\nDòng đầu"

    dialog = EntryDialog(tab.vault, entry)
    assert dialog.image.width() == 400 and dialog.btn_view.isVisibleTo(dialog)
    dialog.remove_photo()
    dialog.save()
    assert tab.vault.journal("mail")[0].image == "" and kinds(tab.vault) == ["journal"]
    tab.load()
    tab.delete()
    assert "07/08/2019" in messages[-1][1] and tab.vault.journal("mail") == [] and not tab.btn_edit.isEnabled()


def test_bad_photo_keeps_the_dialog_open(tab, monkeypatch, messages, tmp_path):
    (tmp_path / "x.jpg").write_bytes(b"khong phai anh")
    choose(monkeypatch, tmp_path / "x.jpg")
    dialog = EntryDialog(tab.vault, Entry(account_id="mail"))
    dialog.choose_photo()
    assert messages[-1][0] == "Chưa thêm được ảnh" and not dialog.has_photo


def test_damaged_photo_can_still_be_edited_without_losing_it(tab, messages, photo):
    entry = tab.vault.save_entry(Entry(account_id="mail", date="2020-01-01", text="x"), photo)
    damage(tab.vault, entry.image)
    dialog = EntryDialog(tab.vault, entry)
    assert messages[-1][0] == "Không xem được ảnh" and dialog.has_photo
    dialog.text_input.setPlainText("sửa chữ")
    dialog.save()
    assert tab.vault.journal("mail")[0].image == entry.image


def test_big_photo_fits_the_screen(tab, qtbot):
    view = PhotoView(picture(1600, 1600))
    qtbot.addWidget(view)
    view.show()
    area = view.screen().availableSize()
    assert view.width() <= area.width() and view.height() <= area.height()


def test_founding_date_is_optional(controller, tab):
    vault = tab.vault
    dialog = AccountDialog(vault, None, vault.get("mail"))
    assert not dialog.journal_form.founded_input.isVisibleTo(dialog.journal_form)
    dialog.save_data()
    assert vault.get("mail").founded_on == ""
    dialog.journal_form.knows_date.setChecked(True)
    dialog.journal_form.founded_input.setDate(dialog.journal_form.founded_input.date().fromString("2012-01-31", Qt.ISODate))
    dialog.save_data()
    assert vault.get("mail").founded_on == "2012-01-31"
    dialog = AccountDialog(vault, None, vault.get("mail"))
    assert dialog.journal_form.knows_date.isChecked() and dialog.journal_form.founded_on() == "2012-01-31"
    new = AccountDialog(vault, None)
    assert not new.journal_form.btn_add.isEnabled() and "lưu tài khoản trước" in new.journal_form.hint.text()


def test_locking_closes_the_photo(controller, tab, qtbot, photo):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from app.ui import dialogs
    tab.vault.save_entry(Entry(account_id="mail", date="2020-01-01", text="x"), photo)
    tab.load()
    QTimer.singleShot(50, lambda: QApplication.activeModalWidget().view_photo())
    QTimer.singleShot(250, controller.session.lock)
    tab.edit()
    assert not controller.session.is_open and QApplication.activeModalWidget() is None
    assert dialogs is journal_tab.dialogs


def test_deleting_for_good_warns_about_the_journal(controller, tab, messages, photo):
    vault = tab.vault
    vault.save_entry(Entry(account_id="mail", date="2020-01-01", text="x"), photo)
    vault.save_entry(Entry(account_id="mail", date="2020-01-02", text="y"))
    vault.set_deleted("mail", True)
    dialog = RecycleBinDialog(vault)
    dialog.table.setCurrentCell(0, 1)
    dialog.delete_permanently()
    assert "2 mục nhật ký và 1 ảnh" in messages[-1][1] and vault.all_accounts() == []


def test_photo_module_never_writes_files():
    for module in (photos, journal_tab):
        text = Path(module.__file__).read_text(encoding="utf-8")
        assert not re.search(r"(?<![\w.])open\(|QFile\(|write_", text)
