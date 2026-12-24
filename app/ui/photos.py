"""Chuẩn bị ảnh trước khi cất vào kho. Mọi thứ nằm trong bộ nhớ, không ghi gì ra ổ đĩa."""
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt
from PySide6.QtGui import QColorSpace, QImage, QImageReader, QPainter

MAX_SIDE = 1600
QUALITY = 85
FILTER = "Ảnh (*.jpg *.jpeg *.png *.webp *.bmp *.gif)"


class PhotoError(ValueError):
    """Câu báo đọc được cho người dùng."""


def prepare(path):
    """Đọc ảnh, xoay theo EXIF, thu nhỏ và trả về JPEG.

    Vẽ sang một ảnh mới nên mọi thông tin kèm theo ảnh gốc, gồm cả vị trí GPS, đều bị bỏ lại.
    """
    reader = QImageReader(path)
    reader.setDecideFormatFromContent(True)  # nhiều ảnh mang đuôi file không đúng loại
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and max(size.width(), size.height()) > 2 * MAX_SIDE:
        # Ảnh rất lớn thì thu nhỏ ngay lúc đọc cho đỡ tốn bộ nhớ, rồi thu nhỏ mịn ở dưới
        reader.setScaledSize(size.scaled(QSize(2 * MAX_SIDE, 2 * MAX_SIDE), Qt.KeepAspectRatio))
    source = reader.read()
    if source.isNull():
        raise PhotoError("Không đọc được ảnh này. App đọc được ảnh JPG, PNG, WebP, BMP và GIF.")
    if source.colorSpace().isValid():
        source.convertToColorSpace(QColorSpace(QColorSpace.SRgb))
    if max(source.width(), source.height()) > MAX_SIDE:
        source = source.scaled(MAX_SIDE, MAX_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    clean = QImage(source.size(), QImage.Format_RGB32)
    clean.fill(Qt.white)  # JPEG không có nền trong suốt
    painter = QPainter(clean)
    painter.drawImage(0, 0, source)
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    if not clean.save(buffer, "JPEG", QUALITY):
        raise PhotoError("Không chuyển được ảnh này sang JPEG.")
    return bytes(data)


def load(data):
    """Ảnh đã cất trong kho, để hiện lên màn hình."""
    return QImage.fromData(data, "JPEG")
