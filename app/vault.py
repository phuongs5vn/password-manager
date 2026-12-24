"""Đọc ghi kho đã mã hóa. Mọi nơi khác chỉ làm việc với Account, không viết SQL.

Khóa dữ liệu ngẫu nhiên mã hóa mọi bản ghi. Mật khẩu chính qua Argon2id ra khóa mở,
và khóa mở chỉ dùng để mã hóa khóa dữ liệu.
"""
import json
import os
import sqlite3
import unicodedata
import uuid
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, fields, replace
from datetime import datetime, timezone
from pathlib import Path

from app import crypto, paths

FORMAT_VERSION = 3
OLD_VERSION = 2  # bản 1.1. Bản đó không biết các trường mới nên phải đổi số để nó không ghi đè
MIN_PASSWORD_LENGTH = 12
DEFAULT_SETTINGS = {
    "auto_lock": True,
    "human_typing": False,
    "autofill_delay": 3,
    "hotkey": "Ctrl+Shift+A",
}
ANCHOR_KINDS = ("sim", "device")
LINK_FIELDS = ("sign_in_with", "second_factors", "recovery")
SCHEMA = """
CREATE TABLE meta    (key TEXT PRIMARY KEY, value BLOB NOT NULL);
CREATE TABLE prefs   (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE records (id TEXT PRIMARY KEY, kind TEXT NOT NULL, blob BLOB NOT NULL);
"""


class VaultError(Exception):
    """Lỗi có câu báo đọc được cho người dùng, không chứa dữ liệu trong kho."""


class VaultLocked(VaultError):
    def __init__(self):
        super().__init__("Kho đang khóa.")


class WrongPassword(VaultError):
    def __init__(self):
        super().__init__("Sai mật khẩu chính.")


class VaultCorrupt(VaultError):
    pass


class VaultReplaced(VaultError):
    def __init__(self):
        super().__init__("File kho đã bị thay bằng một kho khác nên app chưa lưu gì vào đó. "
                         "Hãy đưa đúng file kho trở lại rồi thử lại.")


@dataclass
class Account:
    id: str = ""
    title: str = ""
    username: str = ""
    password: str = ""
    url: str = ""
    note: str = ""
    category: str = ""
    is_favorite: bool = False
    is_deleted: bool = False
    created_at: str = ""           # giờ UTC dạng ISO; trống nghĩa là không biết
    password_changed_at: str = ""
    extra_urls: tuple = ()         # trang khác cũng dùng tài khoản này để đăng nhập
    fill_sequence: str = ""        # kịch bản tự điền, trống là kiểu một trang
    programs: tuple = ()           # phần mềm đã ghi nhớ cho tài khoản này
    # Đường vào, xem links.py. Các tuple chứa id của tài khoản hoặc điểm tựa.
    has_password: bool = True
    sign_in_with: tuple = ()
    second_factors: tuple = ()
    has_backup_codes: bool = False
    recovery: tuple = ()
    founded_on: str = ""           # ngày lập tài khoản dạng ISO, trống là không nhớ

    def to_dict(self):
        data = asdict(self)
        del data["id"]
        return data

    @classmethod
    def from_dict(cls, account_id, data):
        """Bỏ qua trường lạ, trường thiếu nhận giá trị mặc định."""
        known = {f.name for f in fields(cls)} - {"id"}
        return cls(id=account_id, **{k: tuple(v) if isinstance(v, list) else v
                                     for k, v in data.items() if k in known})

    @property
    def identity(self):
        return self.title, self.username, self.url

    @property
    def linked_ids(self):
        return {way for name in LINK_FIELDS for way in getattr(self, name)}

    def with_links(self, change):
        """Bản sao có mọi id trong Đường vào đi qua change(id). Trả về None thì bỏ liên kết đó."""
        return replace(self, **{name: tuple(dict.fromkeys(
            new for new in map(change, getattr(self, name)) if new)) for name in LINK_FIELDS})


@dataclass
class Anchor:
    """Điểm tựa: một chiếc SIM hoặc một thiết bị."""

    id: str = ""
    name: str = ""
    kind: str = "sim"  # sim hoặc device


@dataclass
class Entry:
    """Một mục nhật ký của tài khoản. image là id của bản ghi ảnh, trống là không có ảnh."""

    id: str = ""
    account_id: str = ""
    date: str = ""  # ngày dạng ISO
    text: str = ""
    image: str = ""

    def to_dict(self):
        return {"account": self.account_id, "date": self.date, "text": self.text, "image": self.image}

    @classmethod
    def from_dict(cls, entry_id, data):
        return cls(entry_id, data["account"], data["date"], data["text"], data["image"])


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def password_problem(password):
    """Câu báo nếu mật khẩu chính mới chưa đạt, None nếu đạt."""
    if len(unicodedata.normalize("NFC", password)) < MIN_PASSWORD_LENGTH:
        return f"Mật khẩu phải có ít nhất {MIN_PASSWORD_LENGTH} ký tự."
    if not password.strip():
        return "Mật khẩu không được chỉ gồm dấu cách."
    return None


def _to_bytes(data):
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


class Vault:
    def __init__(self, path=None):
        self.path = Path(path or paths.vault_path())
        self.damaged = 0  # số bản ghi không giải mã được ở lần mở gần nhất
        self.upgraded_copy = None  # bản sao của file kho, nếu lần mở gần nhất vừa đổi định dạng
        self._vault_id = None
        self._forget()

    def _forget(self):
        self._data_key = None
        self._accounts = {}
        self._anchors = {}
        self._journal = {}
        self._settings = {}
        self._settings_id = None
        self._weekly = {}
        self._weekly_id = None

    # ------------------------------------------------------------- file kho

    def exists(self):
        return self.path.exists()

    def _connect(self):
        # mode=rw: file không có thì báo lỗi, không tự tạo file rỗng
        conn = sqlite3.connect(self.path.resolve().as_uri() + "?mode=rw", uri=True)
        conn.execute("PRAGMA secure_delete = ON")  # ghi đè chỗ dữ liệu vừa xóa
        return conn

    @classmethod
    def create(cls, path, password, accounts=(), settings=None, prefs=None):
        """Tạo kho mới trong file tạm, đọc lại để so, rồi mới đặt vào chỗ. Trả về kho đang mở."""
        path = Path(path or paths.vault_path())
        problem = password_problem(password)
        if problem:
            raise VaultError(problem)
        if path.exists():
            raise VaultError("Đã có kho ở nơi lưu này, app không ghi đè.")
        path.parent.mkdir(parents=True, exist_ok=True)
        expected = [replace(a, id=a.id or str(uuid.uuid4())) for a in accounts]
        settings = settings or {}
        temp = path.with_name(path.name + ".tmp")
        cls._remove_temp(temp)
        try:
            cls._write_new(temp, password, expected, settings, prefs or {})
            vault = cls(temp)
            vault.unlock(password)
            if vault.damaged or vault._settings != settings or \
                    vault._accounts != {a.id: a for a in expected}:
                raise VaultError("Kho vừa ghi không khớp với dữ liệu gốc.")
            if path.exists():
                raise VaultError("Đã có kho ở nơi lưu này, app không ghi đè.")
            os.replace(temp, path)
        except sqlite3.Error as error:
            raise VaultError("Không ghi được file kho mới. Ổ đĩa có thể đã đầy.") from error
        finally:
            cls._remove_temp(temp)
        vault.path = path
        return vault

    @staticmethod
    def _remove_temp(temp):
        for name in (temp, temp.with_name(temp.name + "-journal")):
            name.unlink(missing_ok=True)

    @classmethod
    def _write_new(cls, path, password, accounts, settings, prefs):
        vault_id = str(uuid.uuid4())
        data_key = crypto.random_key()
        meta = {"format_version": str(FORMAT_VERSION).encode(), "vault_id": vault_id.encode()}
        meta.update(cls._wrap(password, data_key, vault_id))
        rows = [("account", a.id, a.to_dict()) for a in accounts]
        if settings:
            rows.append(("settings", str(uuid.uuid4()), settings))
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.executescript(SCHEMA)
            conn.executemany("INSERT INTO meta VALUES (?, ?)", meta.items())
            conn.executemany("INSERT INTO prefs VALUES (?, ?)", prefs.items())
            conn.executemany(
                "INSERT INTO records (id, kind, blob) VALUES (?, ?, ?)",
                [(rid, kind, cls._seal_record(data_key, vault_id, kind, rid, data))
                 for kind, rid, data in rows])

    @staticmethod
    def _wrap(password, data_key, vault_id):
        """Mã hóa khóa dữ liệu bằng mật khẩu, luôn với salt mới."""
        salt = crypto.random_salt()
        key = crypto.derive_key(password, salt, crypto.KDF)
        return {"kdf": _to_bytes(crypto.KDF), "salt": salt,
                "wrapped_key": crypto.seal(key, data_key, f"pm2|{vault_id}|key".encode())}

    @staticmethod
    def _seal_record(data_key, vault_id, kind, record_id, data):
        """Ảnh là bytes, các loại khác là dict."""
        return crypto.seal(data_key, data if isinstance(data, bytes) else _to_bytes(data),
                           f"pm2|{vault_id}|{kind}|{record_id}".encode())

    def _read_meta(self, vault_id=None):
        """Có vault_id thì file phải đúng là kho đó."""
        try:
            with closing(self._connect()) as conn:
                meta = {key: bytes(value) if isinstance(value, bytes) else str(value).encode()
                        for key, value in conn.execute("SELECT key, value FROM meta")}
            version = meta["format_version"]
            if version not in (b"%d" % FORMAT_VERSION, b"%d" % OLD_VERSION):
                raise VaultCorrupt("Kho này do một phiên bản khác của app tạo ra.")
            if len(meta["salt"]) != crypto.SALT_BYTES:
                raise ValueError("Salt sai độ dài.")
            meta = {"vault_id": meta["vault_id"].decode(), "salt": meta["salt"], "version": int(version),
                    "wrapped_key": meta["wrapped_key"],
                    "kdf": crypto.check_kdf(json.loads(meta["kdf"]))}
        except (sqlite3.Error, OSError, KeyError, ValueError) as error:
            raise VaultCorrupt("Không đọc được file kho. File có thể đã hỏng.") from error

        if vault_id not in (None, meta["vault_id"]):
            raise VaultReplaced
        return meta

    # ------------------------------------------------------------ mở và khóa

    @property
    def vault_id(self):
        """Mã của kho mở gần nhất, để nhận ra file bị thay bằng kho khác."""
        return self._vault_id

    @property
    def is_open(self):
        return self._data_key is not None

    def _require_open(self):
        if not self.is_open:
            raise VaultLocked

    @staticmethod
    def _unwrap(meta, password):
        key = crypto.derive_key(password, meta["salt"], meta["kdf"])
        try:
            return crypto.open_sealed(key, meta["wrapped_key"], f"pm2|{meta['vault_id']}|key".encode())
        except crypto.InvalidTag:
            raise WrongPassword from None

    def unlock(self, password):
        meta = self._read_meta()
        self.open_with_key(self._unwrap(meta, password), meta["vault_id"])

    def open_with_key(self, data_key, vault_id):
        """Giải mã mọi bản ghi vào bộ nhớ, trừ ảnh. Bản ghi hỏng thì đếm lại, không xóa, không chặn phần còn lại."""
        self.upgraded_copy = None
        if self._read_meta(vault_id)["version"] == OLD_VERSION:
            self._upgrade(vault_id)
        try:
            with closing(self._connect()) as conn:
                rows = conn.execute("SELECT id, kind, blob FROM records WHERE kind != 'image'").fetchall()
        except (sqlite3.Error, OSError) as error:
            raise VaultCorrupt("Không đọc được file kho. File có thể đã hỏng.") from error
        self._forget()
        self._vault_id, self.damaged = vault_id, 0
        for record_id, kind, blob in rows:
            try:
                data = json.loads(crypto.open_sealed(
                    data_key, blob, f"pm2|{vault_id}|{kind}|{record_id}".encode()))
                if kind == "account":
                    self._accounts[record_id] = Account.from_dict(record_id, data)
                elif kind == "anchor":
                    self._anchors[record_id] = Anchor(record_id, data["name"], data["kind"])
                elif kind == "journal":
                    self._journal[record_id] = Entry.from_dict(record_id, data)
                elif kind == "settings":
                    self._settings, self._settings_id = data, record_id
                elif kind == "weekly":
                    self._weekly, self._weekly_id = data, record_id
            except (crypto.InvalidTag, ValueError, TypeError, AttributeError, KeyError):
                self.damaged += 1
        self._data_key = data_key
        if self.upgraded_copy:
            try:
                self.set_settings(upgrade_copy=str(self.upgraded_copy))
            except VaultError:
                pass  # chỉ để nhắc chỗ cất bản sao trong Cài đặt, thiếu cũng không sao

    def _upgrade(self, vault_id):
        """Đổi định dạng file kho, chỉ sau khi đã cất một bản sao nguyên vẹn bên cạnh."""
        try:
            with closing(self._connect()) as conn, conn:
                conn.execute("BEGIN IMMEDIATE")  # không ai ghi được trong lúc chép
                copy = self._keep_copy()
                if Vault(copy)._read_meta(vault_id)["version"] != OLD_VERSION:
                    raise OSError("Bản sao không giống file kho.")
                conn.execute("UPDATE meta SET value = ? WHERE key = 'format_version'",
                             (str(FORMAT_VERSION).encode(),))
        except (sqlite3.Error, OSError, VaultCorrupt) as error:
            raise VaultError(
                "Chưa mở được kho. Bản mới cần đổi định dạng file kho, nhưng app chưa cất được bản sao trước khi "
                "đổi hoặc chưa ghi được vào file. Dữ liệu vẫn nguyên và vẫn mở được bằng bản 1.1. "
                "Hãy xem ổ đĩa còn chỗ không và file kho có đang chỉ cho đọc không.") from error
        self.upgraded_copy = copy

    def _keep_copy(self):
        """Chép file kho sang tên chưa ai dùng, đọc lại để so. Đã có bản sao giống hệt thì dùng luôn."""
        content = self.path.read_bytes()
        for number in range(1, 1000):
            copy = self.path.with_name(f"{self.path.stem}-truoc-ban-2{f'-{number}' if number > 1 else ''}.db")
            if not copy.exists():
                break
            if copy.read_bytes() == content:
                return copy
        temp = copy.with_name(copy.name + ".tmp")
        try:
            with open(temp, "wb") as file:
                file.write(content)
                file.flush()
                os.fsync(file.fileno())
            if temp.read_bytes() != content:
                raise OSError("Bản sao không giống file kho.")
            os.replace(temp, copy)
        finally:
            temp.unlink(missing_ok=True)
        return copy

    def seal_data_key(self, key, aad):
        """Khóa dữ liệu được mã hóa bằng một khóa khác, để mở lại nhanh bằng PIN."""
        self._require_open()
        return crypto.seal(key, self._data_key, aad)

    def lock(self):
        self._forget()

    def verify_password(self, password):
        """Hỏi lại mật khẩu chính trước một việc nhạy cảm."""
        self._require_open()
        try:
            return self._unwrap(self._read_meta(self._vault_id), password) == self._data_key
        except WrongPassword:
            return False

    def change_password(self, current, new):
        """Chỉ mã hóa lại khóa dữ liệu, các bản ghi giữ nguyên."""
        problem = password_problem(new)
        if problem:
            raise VaultError(problem)
        if not self.verify_password(current):
            raise WrongPassword
        meta = self._wrap(new, self._data_key, self._vault_id)
        with self._transaction() as conn:
            conn.executemany("UPDATE meta SET value = ? WHERE key = ?",
                             [(value, key) for key, value in meta.items()])

    # ------------------------------------------------------------------- ghi

    @contextmanager
    def _transaction(self):
        """Ghi được hết hoặc không có gì, và chỉ ghi vào đúng kho đang mở."""
        self._require_open()
        try:
            with closing(self._connect()) as conn, conn:
                conn.execute("BEGIN IMMEDIATE")  # giữ quyền ghi rồi mới so mã kho
                row = conn.execute("SELECT value FROM meta WHERE key = 'vault_id'").fetchone()
                if row is None or row[0] != self._vault_id.encode():
                    raise VaultReplaced
                yield conn
        except (sqlite3.Error, OSError) as error:
            raise VaultError("Chưa lưu được vào file kho, dữ liệu trong file vẫn như trước. "
                             "Ổ đĩa có thể đã đầy, file kho chỉ cho đọc hoặc đang bị app khác giữ.") from error

    def _write(self, records, prefs=None):
        """records gồm (loại, id, dữ liệu). Mọi thứ nằm trong một transaction."""
        with self._transaction() as conn:
            self._put(conn, records)
            conn.executemany("INSERT OR REPLACE INTO prefs VALUES (?, ?)", (prefs or {}).items())

    def _put(self, conn, records):
        conn.executemany(
            "INSERT OR REPLACE INTO records (id, kind, blob) VALUES (?, ?, ?)",
            [(rid, kind, self._seal_record(self._data_key, self._vault_id, kind, rid, data))
             for kind, rid, data in records])

    # ------------------------------------------------------------- tài khoản

    def accounts(self, deleted=False):
        """Tài khoản trong kho, hoặc trong thùng rác. Yêu thích đứng trước, rồi theo tên."""
        self._require_open()
        found = [replace(a) for a in self._accounts.values() if a.is_deleted == deleted]
        return sorted(found, key=lambda a: (not a.is_favorite, a.title.casefold()))

    def all_accounts(self):
        return self.accounts() + self.accounts(deleted=True)

    def get(self, account_id):
        self._require_open()
        return replace(self._accounts[account_id])

    def record_ids(self):
        """id của mọi bản ghi đọc được, mọi loại. Bản ghi mới trùng id sẽ đè lên bản ghi cũ."""
        self._require_open()
        images = {e.image for e in self._journal.values() if e.image}
        others = {self._settings_id, self._weekly_id} - {None}
        return {*self._accounts, *self._anchors, *self._journal, *images, *others}

    def add_many(self, accounts, settings=None, anchors=(), journal=(), images=None):
        """Thêm nguyên trạng, giữ mọi ngày tháng. id trống hoặc đã có thì cấp id mới.

        Phần còn lại dùng khi nhập file, được ghi cùng lúc. Chúng phải có id sẵn và khác
        mọi id trong record_ids(). images là {id: ảnh}.
        """
        self._require_open()
        added = {}
        for account in accounts:
            account_id = account.id
            if not account_id or account_id in self._accounts or account_id in added:
                account_id = str(uuid.uuid4())
            added[account_id] = replace(account, id=account_id)
        records = [("account", rid, a.to_dict()) for rid, a in added.items()]
        records += [("anchor", a.id, {"name": a.name, "kind": a.kind}) for a in anchors]
        records += [("journal", e.id, e.to_dict()) for e in journal]
        records += [("image", image_id, photo) for image_id, photo in (images or {}).items()]
        merged, settings_id = self._merge_settings(settings or {})
        if settings:
            records.append(("settings", settings_id, merged))
        self._write(records)
        self._accounts.update(added)
        self._anchors.update((a.id, replace(a)) for a in anchors)
        self._journal.update((e.id, replace(e)) for e in journal)
        if settings:
            self._settings, self._settings_id = merged, settings_id

    def save(self, account):
        """Thêm hoặc sửa một tài khoản, tự ghi ngày tạo và ngày đổi mật khẩu."""
        self._require_open()
        old = self._accounts.get(account.id)
        account = replace(account, id=account.id or str(uuid.uuid4()))
        if old is None:
            account.created_at = account.password_changed_at = now()
        elif old.password != account.password:
            account.password_changed_at = now()
        self._write([("account", account.id, account.to_dict())])
        self._accounts[account.id] = account
        return replace(account)

    def set_deleted(self, account_id, deleted):
        self.save(replace(self.get(account_id), is_deleted=deleted))

    def _delete(self, ids):
        """Xóa hẳn tài khoản hoặc điểm tựa cùng nhật ký và ảnh, và gỡ mọi liên kết trỏ đến chúng."""
        ids = set(ids)
        entries = [e for e in self._journal.values() if e.account_id in ids]
        gone = ids | {e.id for e in entries} | {e.image for e in entries if e.image}
        changed = [a.with_links(lambda way: None if way in ids else way) for a in self.linked_to(ids)]
        with self._transaction() as conn:
            conn.executemany("DELETE FROM records WHERE id = ?", [(rid,) for rid in gone])
            self._put(conn, [("account", a.id, a.to_dict()) for a in changed])
        self._accounts.update((a.id, a) for a in changed)
        for record_id in gone:
            for records in (self._accounts, self._anchors, self._journal):
                records.pop(record_id, None)

    def linked_to(self, ids):
        """Các tài khoản có Đường vào trỏ đến một trong các id này, không kể chính chúng."""
        self._require_open()
        ids = set(ids)
        return [replace(a) for a in self._accounts.values() if a.id not in ids and a.linked_ids & ids]

    def delete(self, account_id):
        self._delete([account_id])

    def empty_trash(self):
        self._delete([a.id for a in self.accounts(deleted=True)])

    # --------------------------------------------------------------- điểm tựa

    def anchors(self):
        """SIM đứng trước, rồi theo tên."""
        self._require_open()
        return sorted((replace(a) for a in self._anchors.values()),
                      key=lambda a: (a.kind != "sim", a.name.casefold()))

    def save_anchor(self, anchor):
        self._require_open()
        anchor = replace(anchor, id=anchor.id or str(uuid.uuid4()))
        self._write([("anchor", anchor.id, {"name": anchor.name, "kind": anchor.kind})])
        self._anchors[anchor.id] = anchor
        return replace(anchor)

    def delete_anchor(self, anchor_id):
        self._delete([anchor_id])

    # -------------------------------------------------------------- nhật ký

    def journal(self, account_id=None):
        """Nhật ký của một tài khoản, hoặc của cả kho. Mới nhất đứng trước."""
        self._require_open()
        return sorted((replace(e) for e in self._journal.values() if account_id in (None, e.account_id)),
                      key=lambda e: e.date, reverse=True)

    def journal_size(self, ids):
        """(số mục, số ảnh) của các tài khoản này."""
        ids = set(ids)
        entries = [e for e in self.journal() if e.account_id in ids]
        return len(entries), sum(bool(e.image) for e in entries)

    def save_entry(self, entry, photo=None):
        """Thêm hoặc sửa một mục. photo là ảnh mới. Ảnh cũ không còn dùng thì bị xóa cùng lúc."""
        self._require_open()
        old = self._journal.get(entry.id)
        entry = replace(entry, id=entry.id or str(uuid.uuid4()))
        records = []
        if photo:
            entry.image = str(uuid.uuid4())
            records.append(("image", entry.image, photo))
        records.append(("journal", entry.id, entry.to_dict()))
        with self._transaction() as conn:
            if old and old.image != entry.image:
                conn.execute("DELETE FROM records WHERE id = ?", (old.image,))
            self._put(conn, records)
        self._journal[entry.id] = entry
        return replace(entry)

    def delete_entry(self, entry_id):
        self._require_open()
        with self._transaction() as conn:
            conn.execute("DELETE FROM records WHERE id IN (?, ?)", (entry_id, self._journal[entry_id].image))
        del self._journal[entry_id]

    def image(self, image_id):
        """Giải mã một ảnh từ file kho. Không giữ lại trong Vault."""
        self._require_open()
        try:
            with closing(self._connect()) as conn:
                row = conn.execute("SELECT blob FROM records WHERE id = ? AND kind = 'image'", (image_id,)).fetchone()
            return crypto.open_sealed(self._data_key, row[0], f"pm2|{self._vault_id}|image|{image_id}".encode())
        except (sqlite3.Error, OSError, crypto.InvalidTag, ValueError, TypeError) as error:
            raise VaultError("Không đọc được ảnh này trong kho. Ảnh có thể đã hỏng.") from error

    # --------------------------------------------------------------- cài đặt

    def setting(self, key):
        self._require_open()
        return self._settings.get(key, DEFAULT_SETTINGS.get(key))

    def settings(self):
        self._require_open()
        return dict(self._settings)

    def _merge_settings(self, values):
        merged = {k: v for k, v in {**self._settings, **values}.items() if v is not None}
        return merged, self._settings_id or str(uuid.uuid4())

    def set_settings(self, prefs=None, /, **values):
        """Giá trị None nghĩa là xóa mục đó. prefs được ghi cùng lúc, xem get_pref."""
        self._require_open()
        merged, settings_id = self._merge_settings(values)
        self._write([("settings", settings_id, merged)], prefs)
        self._settings, self._settings_id = merged, settings_id

    def weekly(self):
        """Việc của tuần, xem weekly.py. Trống nếu chưa chọn lần nào."""
        self._require_open()
        return dict(self._weekly)

    def set_weekly(self, data):
        self._require_open()
        record_id = self._weekly_id or str(uuid.uuid4())
        self._write([("weekly", record_id, data)])
        self._weekly, self._weekly_id = dict(data), record_id

    def get_pref(self, key, default=None):
        """prefs đọc được khi kho đang khóa, nên chỉ chứa thứ không nhạy cảm như màu nền."""
        try:
            with closing(self._connect()) as conn:
                row = conn.execute("SELECT value FROM prefs WHERE key = ?", (key,)).fetchone()
            return row[0] if row else default
        except (sqlite3.Error, OSError):
            return default
