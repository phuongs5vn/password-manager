"""Cảnh trăng, núi và mặt nước của màn hình khóa, tự vẽ bằng QPainter."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

from app.ui import theme

HORIZON = 0.70  # mặt nước bắt đầu ở 70% chiều cao
# Mỗi dãy núi: độ cao, biên độ, số nếp, lệch pha, và độ đậm của mực
RIDGES = ((0.20, 0.085, 2.1, 0.6, 0.30), (0.13, 0.070, 3.3, 2.4, 0.55), (0.055, 0.045, 4.7, 4.1, 1.0))


def _mix(first, second, amount):
    a, b = QColor(first), QColor(second)
    return QColor(*(round(x + (y - x) * amount) for x, y in
                    ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


def _ridge(width, base, height, rise, wave, folds, phase):
    """Đường sống núi: vài sóng sin chồng nhau, thêm nếp nhỏ cho giống nét cọ."""
    path = QPainterPath(QPointF(0, base))
    steps = max(60, round(width / 6))
    for i in range(steps + 1):
        t = i / steps
        y = (math.sin(t * folds * math.tau / 2 + phase) + 0.45 * math.sin(t * folds * math.tau + phase * 2.3)
             + 0.12 * math.sin(t * folds * 23 + phase * 5) + 0.05 * math.sin(t * folds * 61))
        path.lineTo(width * t, base - height * (rise + wave * y))
    path.lineTo(width, base)
    path.closeSubpath()
    return path


def paint_scene(painter, width, height):
    dark = theme.name() == "dark"
    paper, ink = theme.color("text" if dark else "bg"), theme.color("bg" if dark else "text")
    sky_top = theme.color("bg")
    sky_low = _mix(sky_top, paper if dark else ink, 0.07)
    base = height * HORIZON
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)

    sky = QLinearGradient(0, 0, 0, base)
    sky.setColorAt(0, sky_top)
    sky.setColorAt(1, sky_low)
    painter.fillRect(QRectF(0, 0, width, base + 1), sky)

    # Trăng nằm lệch phải để không vướng chữ ở giữa
    moon, radius = QPointF(width * 0.80, height * 0.24), min(width, height) * 0.095
    glow = QRadialGradient(moon, radius * 4)
    shine = QColor(paper if dark else theme.color("card"))
    for stop, alpha in ((0.0, 70), (0.3, 34), (1.0, 0)):
        shine.setAlpha(alpha)
        glow.setColorAt(stop, shine)
    painter.setBrush(glow)
    painter.drawEllipse(moon, radius * 4, radius * 4)
    disc = QRadialGradient(moon - QPointF(radius * 0.3, radius * 0.3), radius * 1.7)
    disc.setColorAt(0, paper if dark else QColor("#fffdf8"))
    disc.setColorAt(1, _mix(paper, ink, 0.25 if dark else 0.10))
    painter.setBrush(disc)
    if not dark:
        painter.setPen(QPen(theme.color("line_strong"), 1))
    painter.drawEllipse(moon, radius, radius)
    painter.setPen(Qt.NoPen)

    # Núi xa nhạt, núi gần đậm. Chân núi tan vào sương.
    for rise, wave, folds, phase, depth in RIDGES:
        tone = _mix(sky_low, ink if not dark else paper, (0.05 + 0.05 * (1 - depth)) if dark else 0.10 + 0.22 * depth)
        if dark and depth == 1.0:
            tone = _mix(ink, paper, 0.015)
        mist = QLinearGradient(0, base - height * (rise + wave * 1.6), 0, base)
        mist.setColorAt(0, tone)
        fade = QColor(tone)
        fade.setAlpha(255 if depth == 1.0 else 60)
        mist.setColorAt(1, fade)
        painter.setBrush(mist)
        painter.drawPath(_ridge(width, base, height, rise, wave, folds, phase))

    water = QLinearGradient(0, base, 0, height)
    water.setColorAt(0, _mix(sky_low, ink, 0.10 if dark else 0.06))
    water.setColorAt(1, sky_top)
    painter.fillRect(QRectF(0, base, width, height - base), water)

    # Sóng và bóng trăng là những nét ngang; hạt giống cố định nên lần nào cũng vẽ như nhau
    rng = random.Random(7)
    deep = height - base
    stroke = theme.color("text")
    for _ in range(46):
        depth = rng.random() ** 1.4
        length = width * (0.02 + 0.09 * depth) * rng.uniform(0.5, 1.3)
        x, y = rng.uniform(-0.05, 1) * width, base + deep * (0.04 + 0.94 * depth)
        stroke.setAlpha(rng.randint(6, 18))
        painter.setPen(QPen(stroke, 1 + depth, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(x, y), QPointF(x + length, y))
    light = QColor(paper if dark else QColor("#fffdf8"))
    for i in range(26):
        depth = i / 25
        half = radius * (0.95 - 0.55 * depth) * rng.uniform(0.35, 1.0)
        x, y = moon.x() + rng.uniform(-0.25, 0.25) * radius, base + deep * (0.03 + 0.80 * depth)
        light.setAlpha(round((120 if dark else 230) * (1 - depth) ** 1.2) + 8)
        painter.setPen(QPen(light, 1 + 1.4 * depth, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(x - half, y), QPointF(x + half, y))


class SceneWindow(QWidget):
    """Cửa sổ lấy cảnh trên làm nền. Vẽ một lần rồi giữ ảnh, chỉ vẽ lại khi đổi cỡ hoặc đổi theme."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cache = None
        self._cache_key = None

    def paintEvent(self, event):
        key = (self.width(), self.height(), self.devicePixelRatioF(), theme.name())
        if key != self._cache_key:
            ratio = self.devicePixelRatioF()
            self._cache = QPixmap(round(self.width() * ratio), round(self.height() * ratio))
            self._cache.setDevicePixelRatio(ratio)
            painter = QPainter(self._cache)
            paint_scene(painter, self.width(), self.height())
            painter.end()
            self._cache_key = key
        QPainter(self).drawPixmap(0, 0, self._cache)
