"""Sao lưu mã hóa (.pmbackup), xuất JSON thường, và nhập lại cả hai."""
import base64
import json
import os
import uuid
from collections import namedtuple
from dataclasses import replace
from datetime import date
from pathlib import Path

from app import crypto
from app.vault import (ANCHOR_KINDS, DEFAULT_SETTINGS, LINK_FIELDS, Account, Anchor, Entry, VaultError,
                       password_problem)

BACKUP_FORMAT = "password-manager-backup"
JSON_FORMAT = "password-manager-json"
VERSION = 2
READABLE = (1, 2)  # bản 1.1 ghi số 1, thiếu các trường mới
AAD = b"pm2|backup"

TEXT_FIELDS = ("title", "username", "password", "url", "note", "category", "created_at",
               "password_changed_at", "fill_sequence", "founded_on")
LIST_FIELDS = ("extra_urls", "programs", *LINK_FIELDS)
FLAG_FIELDS = {"is_favorite": False, "is_deleted": False, "has_password": True, "has_backup_codes": False}

Imported = namedtuple("Imported", "accounts settings anchors journal images", defaults=((), (), {}))
Saved = namedtuple("Saved", "accounts entries photos broken_photos")


class BackupError(VaultError):
    pass


class NeedPassword(BackupError):
    def __init__(self):
        super().__init__("File này cần mật khẩu sao lưu.")


# ------------------------------------------------------------------------ ghi

def _write(vault, path, content, check=None):
    """Ghi ra file tạm, kiểm tra, rồi mới thay vào chỗ. Lỗi giữa chừng không làm hỏng bản cũ."""
    path = Path(path)
    legacy_file = vault.setting("legacy_file")
    protected = [vault.path] + ([Path(legacy_file["path"])] if legacy_file else [])
    if path.resolve() in [p.resolve() for p in protected]:
        raise BackupError("Không thể ghi đè lên file kho.")
    temp = path.with_name(path.name + ".tmp")
    try:
        with open(temp, "w", encoding="utf-8") as file:
            file.write(json.dumps(content, ensure_ascii=False, indent=2))
            file.flush()
            os.fsync(file.fileno())  # mất điện ngay sau khi thay thì vẫn còn đủ nội dung
        if check:
            check(temp)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_backup(vault, path, password):
    """Sao lưu mọi tài khoản, kể cả thùng rác, cùng nhật ký, ảnh và cài đặt. Trả về số lượng đã ghi.

    Ảnh hỏng không chặn việc sao lưu: mục nhật ký vẫn được ghi, chỉ thiếu ảnh.
    """
    problem = password_problem(password)
    if problem:
        raise BackupError(problem)
    accounts = vault.all_accounts()
    settings = {k: v for k, v in vault.settings().items() if k in DEFAULT_SETTINGS}
    anchors = vault.anchors()
    journal, images, broken = [], {}, 0
    for entry in (e for a in accounts for e in vault.journal(a.id)):
        if entry.image:
            try:
                images[entry.image] = vault.image(entry.image)
            except VaultError:
                entry.image = ""
                broken += 1
        journal.append(entry)
    records = [{"kind": "account", "id": a.id, "data": a.to_dict()} for a in accounts]
    records += [{"kind": "anchor", "id": a.id, "data": _anchor_dict(a)} for a in anchors]
    records += [{"kind": "journal", "id": e.id, "data": e.to_dict()} for e in journal]
    records += [{"kind": "image", "id": image_id, "data": base64.b64encode(photo).decode()}
                for image_id, photo in images.items()]
    records.append({"kind": "settings", "data": settings})
    salt = crypto.random_salt()
    key = crypto.derive_key(password, salt, crypto.KDF)
    data = crypto.seal(key, json.dumps({"records": records}, ensure_ascii=False).encode("utf-8"), AAD)
    content = {"format": BACKUP_FORMAT, "version": VERSION, "kdf": crypto.KDF,
               "salt": base64.b64encode(salt).decode(), "data": base64.b64encode(data).decode()}

    def check(temp):
        if read_file(temp, password) != Imported(accounts, settings, anchors, journal, images):
            raise BackupError("Bản sao lưu vừa ghi không khớp với kho.")

    _write(vault, path, content, check)
    return Saved(len(accounts), len(journal), len(images), broken)


def export_json(vault, path):
    """Xuất mọi trường và phần chữ của nhật ký, KHÔNG mã hóa, không gồm thùng rác. Trả về số tài khoản."""
    accounts = vault.accounts()
    _write(vault, path, {"format": JSON_FORMAT, "version": VERSION,
                         "accounts": [{"id": a.id, **a.to_dict()} for a in accounts],
                         "anchors": [{"id": a.id, **_anchor_dict(a)} for a in vault.anchors()],
                         "journal": [{"account": e.account_id, "date": e.date, "text": e.text}
                                     for a in accounts for e in vault.journal(a.id) if e.text]})
    return len(accounts)


def _anchor_dict(anchor):
    return {"name": anchor.name, "kind": anchor.kind}


# ------------------------------------------------------------------------ đọc

def read_file(path, password=None):
    """Đọc và kiểm tra hết file, chưa ghi gì vào kho. Lỗi chỉ nêu số thứ tự, không nêu nội dung."""
    try:
        content = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except OSError as error:
        raise BackupError("Không đọc được file.") from error
    except (ValueError, RecursionError):
        raise BackupError("File này không phải JSON hợp lệ.") from None
    if isinstance(content, list):  # JSON của bản cũ, chỉ có 5 trường
        return Imported(_accounts(content), {})
    kind = content.get("format") if isinstance(content, dict) else None
    if kind not in (BACKUP_FORMAT, JSON_FORMAT):
        raise BackupError("File này không phải bản sao lưu hay file xuất của app.")
    if content.get("version") not in READABLE:
        raise BackupError("File này do phiên bản khác của app tạo ra.")
    if kind == JSON_FORMAT:
        accounts = _accounts(content.get("accounts"))
        return Imported(accounts, {}, _anchors(content.get("anchors") or []),
                        _journal(content.get("journal") or [], accounts))
    if password is None:
        raise NeedPassword
    return _read_backup(content, password)


def _read_backup(content, password):
    try:
        key = crypto.derive_key(password, base64.b64decode(content["salt"], validate=True), content["kdf"])
        data = crypto.open_sealed(key, base64.b64decode(content["data"], validate=True), AAD)
    except crypto.InvalidTag:
        raise BackupError("Sai mật khẩu sao lưu, hoặc file đã bị sửa.") from None
    except (KeyError, TypeError, ValueError):
        raise BackupError("Bản sao lưu bị hỏng.") from None
    records = json.loads(data)["records"]
    accounts = _accounts([{**r["data"], "id": r["id"]} for r in records if r["kind"] == "account"])
    settings = next((r["data"] for r in records if r["kind"] == "settings"), {})
    anchors = _anchors([{**r["data"], "id": r["id"]} for r in records if r["kind"] == "anchor"])
    images = {r["id"]: base64.b64decode(r["data"]) for r in records if r["kind"] == "image"}
    journal = _journal([{**r["data"], "id": r["id"]} for r in records if r["kind"] == "journal"], accounts, images)
    return Imported(accounts, {k: v for k, v in settings.items() if k in DEFAULT_SETTINGS}, anchors, journal, images)


def _accounts(items):
    if not isinstance(items, list):
        raise BackupError("File thiếu danh sách tài khoản.")
    return [_account(item, number) for number, item in enumerate(items, 1)]


def _anchors(items):
    try:
        anchors = [Anchor(item["id"], item["name"], item["kind"]) for item in items]
    except (KeyError, TypeError):
        anchors = None
    if anchors is None or not all(isinstance(text, str) and text for a in anchors for text in (a.id, a.name)) \
            or any(a.kind not in ANCHOR_KINDS for a in anchors):
        raise BackupError("File có điểm tựa không hợp lệ.")
    return anchors


def _is_date(text):
    try:
        return date.fromisoformat(text).isoformat() == text
    except (TypeError, ValueError):
        return False


def _journal(items, accounts, images=()):
    """Mỗi mục phải thuộc về một tài khoản có trong file."""
    known = {a.id for a in accounts if a.id}
    entries = []
    for number, item in enumerate(items if isinstance(items, list) else [None], 1):
        if not isinstance(item, dict) or not isinstance(item.get("account"), str) or item["account"] not in known \
                or not _is_date(item.get("date")) or not isinstance(item.get("text"), str):
            raise BackupError(f"Mục nhật ký thứ {number} trong file không hợp lệ.")
        entry_id, image = item.get("id"), item.get("image")
        entries.append(Entry(entry_id if isinstance(entry_id, str) else "", item["account"], item["date"], item["text"],
                             image if isinstance(image, str) and image in images else ""))
    return entries


def _account(item, number):
    if not isinstance(item, dict) or not isinstance(item.get("password"), str):
        raise BackupError(f"Tài khoản thứ {number} trong file thiếu mật khẩu.")
    values = {}
    for name in TEXT_FIELDS:
        value = item.get(name)
        if value is not None and not isinstance(value, str):
            raise BackupError(f"Tài khoản thứ {number} có trường {name} không hợp lệ.")
        values[name] = value or ""
    if values["founded_on"] and not _is_date(values["founded_on"]):
        raise BackupError(f"Tài khoản thứ {number} có trường founded_on không hợp lệ.")
    for name, default in FLAG_FIELDS.items():
        value = item.get(name)
        if value not in (True, False, None):
            raise BackupError(f"Tài khoản thứ {number} có trường {name} không hợp lệ.")
        values[name] = default if value is None else bool(value)
    for name in LIST_FIELDS:
        value = item.get(name) or []
        if not isinstance(value, list) or not all(isinstance(text, str) for text in value):
            raise BackupError(f"Tài khoản thứ {number} có trường {name} không hợp lệ.")
        values[name] = tuple(value)
    account_id = item.get("id")
    return Account(id=account_id if isinstance(account_id, str) else "", **values)


# ----------------------------------------------------------------------- nhập

def count_duplicates(vault, accounts):
    """Trả về (số trùng, số khác) so với kho, tính cả thùng rác.

    Trùng là cùng tên, username và địa chỉ web. Khác là trùng như vậy nhưng mật khẩu hoặc
    ghi chú không giống bản nào trong kho, nên bỏ qua thì phần khác đó không vào kho.
    """
    existing = {}
    for account in vault.all_accounts():
        existing.setdefault(account.identity, set()).add((account.password, account.note))
    duplicates = [a for a in accounts if a.identity in existing]
    return len(duplicates), sum((a.password, a.note) not in existing[a.identity] for a in duplicates)


def apply_import(vault, imported, keep_duplicates):
    """Ghi tất cả trong một transaction. Trả về số tài khoản đã thêm.

    Không bao giờ sửa tài khoản đang có. Tài khoản trùng bị bỏ qua thì mục nhật ký nào chưa có
    vẫn được thêm vào tài khoản sẵn có, để nhập lại bản sao lưu không làm mất kỷ niệm.
    """
    current = vault.all_accounts()
    existing = {a.identity: a.id for a in reversed(current)}
    accounts = [a for a in imported.accounts if keep_duplicates or a.identity not in existing]
    # Trong file, Đường vào trỏ theo id của file. Vào kho thì mỗi mục có thể mang id khác.
    ids = {a.id: existing[a.identity] for a in imported.accounts if a.id and a.identity in existing}
    anchors, known = [], {(a.name, a.kind): a.id for a in vault.anchors()}
    taken = {a.id for a in current} | set(known.values())
    for anchor in imported.anchors:
        key = (anchor.name, anchor.kind)
        if key not in known:
            known[key] = _free_id(anchor.id, taken)
            anchors.append(replace(anchor, id=known[key]))
        ids[anchor.id] = known[key]
    renamed = []
    for account in accounts:
        renamed.append(replace(account, id=_free_id(account.id, taken)))
        if account.id:
            ids[account.id] = renamed[-1].id
    journal, images = _new_entries(vault, imported, ids)
    vault.add_many([a.with_links(ids.get) for a in renamed],
                   None if current else imported.settings,  # cài đặt chỉ vào kho trống
                   anchors, journal, images)
    return len(accounts)


def _new_entries(vault, imported, ids):
    """Các mục nhật ký chưa có trong kho, đã đổi sang id của kho. Trả về (các mục, ảnh của chúng)."""
    current = vault.journal()
    taken = {e.id for e in current} | {e.image for e in current}
    entries, images = [], {}
    for entry in imported.journal:
        entry = replace(entry, account_id=ids[entry.account_id])
        photo = imported.images.get(entry.image)
        if any(_same_entry(vault, old, entry, photo) for old in current):
            continue
        entry.id = _free_id(entry.id, taken)
        if photo:
            entry.image = _free_id(entry.image, taken)
            images[entry.image] = photo
        entries.append(entry)
    return entries, images


def _same_entry(vault, old, new, photo):
    """File không có ảnh, như JSON, thì chỉ so ngày và chữ."""
    if (old.account_id, old.date, old.text) != (new.account_id, new.date, new.text):
        return False
    try:
        return not photo or bool(old.image) and vault.image(old.image) == photo
    except VaultError:  # ảnh trong kho đã hỏng nên phải lấy ảnh trong file
        return False


def _free_id(wanted, taken):
    """Giữ id cũ nếu chưa ai dùng. Ghi luôn id vừa cấp vào taken."""
    found = wanted if wanted and wanted not in taken else str(uuid.uuid4())
    taken.add(found)
    return found
