"""Tạo kho mẫu để xem thử app và chụp ảnh. Mọi tên, email và mật khẩu ở đây đều là giả.

    python tools/demo_vault.py <thư mục>

Kho nằm ở <thư mục>/PasswordManager/vault.db. Script in ra cách mở app với kho này, còn kho
thật của bạn không bị động đến.
"""
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPolygonF

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import paths  # noqa: E402
from app.generator import generate  # noqa: E402
from app.vault import Account, Anchor, Entry, Vault, VaultError  # noqa: E402

PASSWORD = "kho mau de xem thu"
MAIL = "mau.nguyen@example.com"
OLD_PASSWORD = "matkhau123"  # cố ý yếu và dùng chung, để trang Sức khỏe có việc để báo

ANCHORS = [Anchor("sim", "SIM chính", "sim"), Anchor("phone", "Điện thoại", "device")]


def _account(key, title, username, category, url="", password=None, **more):
    has_password = more.get("has_password", True)
    return Account(id=key, title=title, username=username, category=category, url=url,
                   password=password or (generate() if has_password else ""),
                   created_at="2026-01-05T02:00:00+00:00",
                   password_changed_at="2026-01-05T02:00:00+00:00" if has_password else "", **more)


def accounts():
    return [
        _account("gmail", "Gmail chính", MAIL, "Email", "https://accounts.google.com", is_favorite=True,
                 fill_sequence="{USERNAME}{ENTER}{WAIT_PASSWORD}{PASSWORD}", founded_on="2015-09-01",
                 second_factors=("sim",), recovery=("sim",), note="Email dùng để khôi phục nơi khác"),
        _account("bank", "Ngân hàng Mẫu", "maunguyen", "Bank", "https://nganhang.example.com", is_favorite=True,
                 second_factors=("sim",), recovery=("sim",)),
        _account("github", "GitHub", "mau-nguyen", "Work", "https://github.com",
                 second_factors=("phone",), has_backup_codes=True, recovery=("gmail",)),
        _account("github-lop", "GitHub của lớp", "lop-mau", "Study", "https://github.com", recovery=("school",)),
        _account("facebook", "Facebook", MAIL, "Social", "https://www.facebook.com",
                 second_factors=("sim",), recovery=("gmail",)),
        _account("steam", "Steam", "mau_gamer", "Game", "https://store.steampowered.com", founded_on="2016-07-20",
                 second_factors=("phone",), recovery=("gmail",), note="Có nhật ký và ảnh"),
        _account("shop", "Cửa hàng Mẫu", MAIL, "Social", "https://cuahang.example.com",
                 has_password=False, sign_in_with=("gmail",), note="Đăng nhập bằng Google"),
        _account("school", "Cổng sinh viên", "mau.sv@example.com", "Study", "https://truong.example.com",
                 recovery=("gmail",)),
        _account("library", "Thư viện trường", "mau.sv@example.com", "Study", "https://thuvien.example.com",
                 OLD_PASSWORD, recovery=("school",)),
        _account("forum", "Diễn đàn cũ", "maunguyen", "Social", "https://diendan.example.com",
                 OLD_PASSWORD, recovery=("gmail",)),
    ]


ENTRIES = [
    ("gmail", "2015-09-01", "Địa chỉ email đầu tiên, lập trong phòng máy của trường.", False),
    ("steam", "2016-07-20", "Mua game đầu tiên bằng tiền để dành.", False),
    ("steam", "2021-12-24", "Leo tới đỉnh núi lúc bốn giờ sáng, cả nhóm đứng xem mặt trời mọc.", True),
]


def picture():
    """Ảnh vẽ bằng code: mặt trời mọc sau dãy núi."""
    image = QImage(1200, 750, QImage.Format_RGB32)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    sky = QLinearGradient(0, 0, 0, 750)
    for at, color in ((0, "#27374d"), (0.55, "#c8795a"), (1, "#f0c48a")):
        sky.setColorAt(at, QColor(color))
    painter.fillRect(image.rect(), sky)
    painter.setBrush(QColor("#f7dfae"))
    painter.drawEllipse(QPointF(780, 430), 78, 78)
    for color, peaks in (("#6b5a66", [(0, 520), (210, 380), (420, 510), (640, 400), (900, 530), (1200, 430)]),
                         ("#33323f", [(0, 610), (300, 500), (560, 630), (820, 540), (1200, 660)])):
        painter.setBrush(QColor(color))
        painter.drawPolygon(QPolygonF([QPointF(0, 750), *(QPointF(x, y) for x, y in peaks), QPointF(1200, 750)]))
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "JPEG", 85)
    return bytes(data)


def create(folder):
    """Trả về kho mẫu đang mở. Không ghi vào nơi lưu kho thật và không ghi đè kho đã có."""
    path = Path(folder).resolve() / "PasswordManager" / "vault.db"
    if path == paths.vault_path().resolve():
        raise VaultError("Đây là nơi lưu kho thật. Hãy chọn thư mục khác cho kho mẫu.")
    vault = Vault.create(path, PASSWORD)
    vault.add_many(accounts(), anchors=ANCHORS)
    for account_id, day, text, has_photo in ENTRIES:
        vault.save_entry(Entry(account_id=account_id, date=day, text=text), picture() if has_photo else None)
    return vault


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    try:
        vault = create(sys.argv[1])
    except (VaultError, OSError) as error:
        print(f"Chưa tạo được kho mẫu. {error}")
        return 1
    print(f"Đã tạo {vault.path}\nMật khẩu chính của kho mẫu: {PASSWORD}\n\nMở app với kho mẫu, trong PowerShell:\n"
          f"  $env:LOCALAPPDATA = \"{vault.path.parent.parent}\"\n  python main.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
