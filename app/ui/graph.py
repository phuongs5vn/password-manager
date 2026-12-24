"""Sơ đồ các tài khoản dựa vào nhau. Chỉ để nhìn và bấm, mọi kết quả đều có ở danh sách bên cạnh."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QGraphicsItem, QGraphicsPathItem, QGraphicsScene, QGraphicsView

from app.ui import theme

STATE_LABELS = {"lost": "Mất", "locked_out": "Mất hẳn", "needs_recovery": "Phải khôi phục",
                "weakened": "Yếu đi", "unknown": "Chưa đủ thông tin", "safe": "Không sao"}
NODE_HEIGHT, ROW, GAP, MARGIN, MAX_WIDTH = 42, 52, 34, 8, 190


def _font(size, weight=QFont.Normal):
    font = QFont(theme.BODY_FONT)
    font.setPixelSize(size)
    font.setWeight(weight)
    return font


class Node(QGraphicsItem):
    def __init__(self, item_id, name, state, width, clicked):
        super().__init__()
        self.item_id, self.name, self.state, self.width = item_id, name, state, width
        self._clicked = clicked
        self.setZValue(1)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(name)

    def boundingRect(self):
        return QRectF(-1, -1, self.width + 2, NODE_HEIGHT + 2)

    def paint(self, painter, option, widget=None):
        gone = self.state in ("lost", "locked_out")
        painter.setPen(QPen(theme.color("danger" if gone or self.state == "needs_recovery" else "line_strong"),
                            1.4 if gone else 1, Qt.DashLine if self.state in ("needs_recovery", "weakened") else Qt.SolidLine))
        painter.setBrush(theme.color("seal") if self.state == "lost" else theme.color("field"))
        painter.drawRoundedRect(QRectF(0, 0, self.width, NODE_HEIGHT), 9, 9)
        text = STATE_LABELS.get(self.state, "")
        painter.setPen(theme.color("seal_text" if self.state == "lost" else "text"))
        self._line(painter, self.name, _font(13, QFont.Medium), QRectF(10, 4 if text else 0, self.width - 20,
                                                                       20 if text else NODE_HEIGHT))
        if text:
            if self.state != "lost":
                painter.setPen(theme.color("danger" if self.state in ("locked_out", "needs_recovery") else "muted"))
            self._line(painter, text, _font(11), QRectF(10, 22, self.width - 20, 16))

    def _line(self, painter, text, font, rect):
        painter.setFont(font)
        painter.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter | Qt.TextSingleLine,
                         QFontMetrics(font).elidedText(text, Qt.ElideRight, int(rect.width())))

    def mousePressEvent(self, event):
        event.accept()  # có nhận lúc bấm xuống thì mới được báo lúc nhả ra

    def mouseReleaseEvent(self, event):
        if self.contains(event.pos()):
            self._clicked(self.item_id)


class Graph(QGraphicsView):
    toggled = Signal(str)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.Antialiasing)
        self.setFrameShape(QFrame.NoFrame)
        self.setBackgroundBrush(Qt.transparent)
        self.viewport().setAutoFillBackground(False)
        self.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.NoFocus)  # bàn phím dùng các nút ở trên và danh sách bên phải
        self.setAccessibleName("Sơ đồ tài khoản")
        self.nodes = {}
        self._data = ((), {}, (), {})

    def show_map(self, columns, names, edges, states):
        """columns: ba danh sách id. edges: (từ, đến, có phải khôi phục). states trống nghĩa là chưa thử mất gì."""
        self._data = (columns, names, edges, states)
        self._draw()

    def clear(self):
        self.show_map((), {}, (), {})

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._draw()

    def _draw(self):
        columns, names, edges, states = self._data
        scene = self.scene()
        scene.clear()
        self.nodes = {}
        space = self.width() - 14 - 2 * MARGIN  # chừa chỗ cho thanh cuộn dọc
        width = min(MAX_WIDTH, max(90, (space - 2 * GAP) / 3))
        step = width + max(GAP, (space - 3 * width) / 2)
        for number, column in enumerate(columns):
            for row, item_id in enumerate(column):
                node = Node(item_id, names[item_id], states.get(item_id), width, self.toggled.emit)
                node.setPos(MARGIN + number * step, MARGIN + row * ROW)
                scene.addItem(node)
                self.nodes[item_id] = node
        for start, end, recovery in edges:
            if start in self.nodes and end in self.nodes:
                scene.addItem(self._edge(self.nodes[start], self.nodes[end], recovery,
                                         states.get(start) in ("lost", "locked_out")))
        rows = max(map(len, columns), default=0)
        scene.setSceneRect(0, 0, self.width() - 16, 2 * MARGIN + rows * ROW)

    def _edge(self, start, end, recovery, broken):
        y1, y2 = start.y() + NODE_HEIGHT / 2, end.y() + NODE_HEIGHT / 2
        if start.x() == end.x():  # cùng cột thì vòng ra bên phải
            x1 = x2 = start.x() + start.width
            bend1 = bend2 = x1 + GAP * 0.8
        elif start.x() < end.x():
            x1, x2 = start.x() + start.width, end.x()
            bend1, bend2 = x1 + GAP * 0.7, x2 - GAP * 0.7
        else:
            x1, x2 = start.x(), end.x() + end.width
            bend1, bend2 = x1 - GAP * 0.7, x2 + GAP * 0.7
        path = QPainterPath()
        path.moveTo(x1, y1)
        path.cubicTo(bend1, y1, bend2, y2, x2, y2)
        item = QGraphicsPathItem(path)
        item.setPen(QPen(theme.color("danger" if broken else "muted", 230 if broken else 110), 1.2,
                         Qt.DashLine if recovery else Qt.SolidLine))
        return item
