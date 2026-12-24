"""Các mảnh giao diện dùng chung: nhãn, nút, thẻ, con dấu, tiêu đề trang."""
from PySide6.QtCore import QPoint, QPointF, QRect, QSize, Qt
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFrame, QHeaderView, QLabel, QLayout, QPushButton,
                               QScrollArea, QTabWidget, QTableWidget, QVBoxLayout, QWidget)

from app.ui import theme

APP_NAME = "Password Manager"


def label(text="", role=None, wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)  # tên tài khoản và tiêu đề trang không được hiểu thành HTML
    widget.setWordWrap(wrap)
    if role:
        widget.setProperty("role", role)
    if role == "label":
        widget.setFont(theme.mono_font(11, spacing=1.0))
    return widget


def breakable(path):
    """Đường dẫn không có dấu cách nên không tự xuống dòng được. Thêm chỗ ngắt vô hình sau mỗi dấu gạch."""
    return str(path).replace("\\", "\\\u200b")


def button(text, on_click=None, variant=None, checkable=False):
    """variant: primary, danger, chip hoặc để trống. Chữ hiện viết hoa nhưng text() vẫn như đã đặt."""
    widget = QPushButton(text)
    widget.setFont(theme.mono_font(11 if variant == "chip" else 12))
    widget.setCheckable(checkable)
    if variant:
        widget.setProperty("variant", variant)
    if on_click:
        widget.clicked.connect(lambda: on_click())
    return widget


class Choices:
    """Nhóm nút chỉ một nút được chọn. Khác QButtonGroup ở chỗ phím Tab tới được mọi nút."""

    def __init__(self):
        self.buttons = []

    def add(self, item):
        self.buttons.append(item)
        item.clicked.connect(lambda: self.select(item))  # bấm lại nút đang chọn thì vẫn chọn
        return item

    def select(self, item):
        for other in self.buttons:
            other.setChecked(other is item)

    def clear(self):
        for item in self.buttons:
            item.setParent(None)
            item.deleteLater()
        self.buttons = []


class Dialog(QDialog):
    """Hộp thoại có lề chung, và luôn đủ cao cho các dòng chữ tự xuống dòng."""

    def __init__(self, title, parent=None, width=460):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(24, 20, 24, 20)
        self.body.setSpacing(10)

    def showEvent(self, event):
        super().showEvent(event)
        needed = self.body.totalHeightForWidth(self.width()) if self.body.hasHeightForWidth() else 0
        if needed > self.height():
            self.resize(self.width(), needed)


class Dropdown(QComboBox):
    """QSS bỏ mất mũi tên của ô chọn nên phải tự vẽ. Cuộn chuột không đổi giá trị ngoài ý muốn."""

    def __init__(self, options=()):
        """options gồm các cặp (chữ hiện ra, giá trị)."""
        super().__init__()
        self.setFocusPolicy(Qt.StrongFocus)
        for text, value in options:
            self.addItem(text, value)

    def wheelEvent(self, event):
        event.ignore()

    def choose(self, value):
        self.setCurrentIndex(max(0, self.findData(value)))

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(theme.color("muted" if self.isEnabled() else "disabled"), 1.6, Qt.SolidLine, Qt.RoundCap))
        x, y = self.width() - 20, self.height() / 2 - 2
        painter.drawPolyline([QPointF(x - 5, y), QPointF(x, y + 5), QPointF(x + 5, y)])


def seal(big=False):
    """Con dấu đỏ, điểm nhấn duy nhất của app."""
    widget = label("P", "bigseal" if big else "seal")
    size = 60 if big else 32
    widget.setFixedSize(size, size)
    widget.setAlignment(Qt.AlignCenter)
    widget.setAccessibleName(APP_NAME)
    return widget


def card(*widgets, margins=(18, 14, 18, 14)):
    frame = QFrame()
    frame.setProperty("role", "card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(*margins)
    for widget in widgets:
        layout.addWidget(widget)
    return frame


def page_header(kicker, title):
    """Nhãn nhỏ dạng "/ KHO CỦA BẠN", dưới là tiêu đề lớn."""
    layout = QVBoxLayout()
    layout.setSpacing(2)
    layout.addWidget(label(f"/ {kicker}", "label"))
    layout.addWidget(label(title, "title"))
    return layout


def tab_widget():
    widget = QTabWidget()
    widget.setDocumentMode(True)
    widget.tabBar().setDrawBase(False)  # đường kẻ mặc định không theo màu của theme
    widget.tabBar().setExpanding(False)
    return widget


def scroll(content):
    """Bọc nội dung dài để cửa sổ thấp vẫn xem được hết."""
    content.setProperty("role", "scroll")
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setFocusPolicy(Qt.NoFocus)
    area.viewport().setAutoFillBackground(False)
    content.setAutoFillBackground(False)
    area.setWidget(content)
    return area


def account_table(columns):
    """Bảng chọn cả dòng, chỉ đọc. Tab đi ra khỏi bảng chứ không nhảy từng ô."""
    table = QTableWidget()
    table.setColumnCount(len(columns))
    table.setHorizontalHeaderLabels([text.upper() for text in columns])
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.horizontalHeader().setHighlightSections(False)
    table.horizontalHeader().setFont(theme.mono_font(11, spacing=1.0))
    table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(42)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setTabKeyNavigation(False)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.hideColumn(0)
    return table


class FlowLayout(QLayout):
    """Xếp widget từ trái sang phải, hết chỗ thì xuống dòng."""

    def __init__(self, parent=None, spacing=8):
        super().__init__(parent)
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)
        self._items = []

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, move=True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _arrange(self, rect, move):
        x, y, row = rect.x(), rect.y(), 0
        for item in self._items:
            if item.isEmpty():
                continue
            size = item.sizeHint()
            if x > rect.x() and x + size.width() > rect.right() + 1:
                x, y, row = rect.x(), y + row + self.spacing(), 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), size))
            x += size.width() + self.spacing()
            row = max(row, size.height())
        return y + row - rect.y()


def clear_layout(layout):
    while (item := layout.takeAt(0)) is not None:
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()


def flow(*widgets, spacing=8):
    holder = QWidget()
    layout = FlowLayout(holder, spacing)
    for widget in widgets:
        layout.addWidget(widget)
    return holder
