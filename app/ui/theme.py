"""Màu, font và QSS của cả app. Không nơi nào khác được gọi setStyleSheet.

Đổi theme là đổi ngay, vì mọi widget đều lấy màu từ đây.
"""
from string import Template

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

from app import paths

# Màu có 8 chữ số thì hai chữ số đầu là độ đục
PALETTES = {
    "dark": {
        "bg": "#0b0b0c", "card": "#0f0f11", "field": "#111113", "selected": "#1d1c1b",
        "text": "#ece8e1", "soft": "#d2cdc4", "muted": "#8f8c86", "disabled": "#5f5d59",
        "line": "#1aece8e1", "line_strong": "#33ece8e1", "danger": "#e08074",
        "seal": "#b23a2e", "seal_text": "#f6efe6", "seal_line": "#d08a80",
    },
    "light": {
        "bg": "#ece8e1", "card": "#f6efe6", "field": "#fbf7f1", "selected": "#e4ddd1",
        "text": "#0b0b0c", "soft": "#3a3835", "muted": "#5f5d59", "disabled": "#a09c95",
        "line": "#1f0b0b0c", "line_strong": "#400b0b0c", "danger": "#8f2a20",
        "seal": "#b23a2e", "seal_text": "#f6efe6", "seal_line": "#d08a80",
    },
}
DEFAULT = "dark"
TITLE_FONT, BODY_FONT, MONO_FONT = "Playfair Display", "Be Vietnam Pro", "JetBrains Mono"

QSS = Template("""
QWidget { color: $text; font-family: "Be Vietnam Pro", "Segoe UI"; font-size: 14px; }
QToolTip { background: $card; color: $text; border: 1px solid $line_strong; padding: 4px; }

QLabel { background: transparent; }
QLabel[role="muted"] { color: $muted; }
QLabel[role="soft"] { color: $soft; }
QLabel[role="danger"] { color: $danger; }
QLabel[role="label"] { color: $muted; font-family: "JetBrains Mono", Consolas; font-size: 11px; }
QLabel[role="heading"] { font-family: "Playfair Display", Georgia; font-size: 20px; font-weight: 700; }
QLabel[role="title"] { font-family: "Playfair Display", Georgia; font-size: 30px; font-weight: 900; }
QLabel[role="brand"] { font-family: "Playfair Display", Georgia; font-size: 22px; font-weight: 900; }
QLabel[role="seal"] { background: $seal; color: $seal_text; border: 1px solid $seal_line; border-radius: 4px;
    font-family: "Playfair Display", Georgia; font-weight: 900; font-size: 16px; }
QLabel[role="bigseal"] { background: $seal; color: $seal_text; border: 1px solid $seal_line; border-radius: 6px;
    font-family: "Playfair Display", Georgia; font-weight: 900; font-size: 28px; }

QFrame[role="card"] { background: $card; border: 1px solid $line; border-radius: 18px; }

QLineEdit, QComboBox, QPlainTextEdit, QSpinBox, QKeySequenceEdit QLineEdit, QDateEdit {
    background: $field; color: $text; border: 1px solid $line_strong; border-radius: 12px; padding: 9px 14px;
    selection-background-color: $text; selection-color: $bg; }
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QSpinBox:focus, QDateEdit:focus { border: 1px solid $text; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled { color: $disabled; }
QLineEdit[role="secret"] { font-family: "JetBrains Mono", Consolas; }
QComboBox::drop-down { border: none; width: 34px; }
QComboBox::down-arrow { image: none; }
QComboBox QAbstractItemView { background: $card; color: $text; border: 1px solid $line_strong; outline: 0;
    selection-background-color: $selected; selection-color: $text; }

QPushButton { background: transparent; color: $text; border: 1px solid $line_strong; border-radius: 19px;
    min-height: 36px; padding: 0 18px; font-family: "JetBrains Mono", Consolas; font-size: 12px; font-weight: 500; }
QPushButton:hover { border-color: $text; }
QPushButton:focus { border: 2px solid $text; padding: 0 17px; min-height: 34px; }
QPushButton:disabled { color: $disabled; border-color: $line; }
QPushButton[variant="primary"], QPushButton:checked { background: $text; color: $bg; border-color: $text; }
QPushButton[variant="primary"]:hover { background: $soft; }
QPushButton[variant="primary"]:focus, QPushButton:checked:focus { border: 3px double $bg; padding: 0 16px; min-height: 32px; }
QPushButton[variant="primary"]:disabled { background: $line_strong; color: $muted; border-color: $line; }
QPushButton[variant="danger"] { color: $danger; border-color: $seal; }
QPushButton[variant="danger"]:hover { background: $seal; color: $seal_text; }
QPushButton[variant="danger"]:focus { border: 2px solid $danger; }
QPushButton[variant="danger"]:disabled { color: $disabled; border-color: $line; }
QPushButton[variant="chip"] { min-height: 26px; border-radius: 14px; padding: 0 13px; font-size: 11px; }
QPushButton[variant="chip"]:focus { min-height: 24px; padding: 0 12px; }
QPushButton[variant="chip"]:checked:focus { min-height: 22px; padding: 0 11px; }

QCheckBox { spacing: 10px; padding: 3px; border: 1px solid transparent; border-radius: 6px; background: transparent; }
QCheckBox:focus { border: 1px solid $text; }
QCheckBox:disabled { color: $disabled; }
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid $muted; border-radius: 4px; background: $field; }
QCheckBox::indicator:checked { width: 6px; height: 6px; border: 5px solid $text; background: $bg; }

QTableView, QListView { background: transparent; border: 1px solid transparent; border-radius: 6px;
    gridline-color: transparent; outline: 0; }
QTableView:focus, QListView:focus { border: 1px solid $line_strong; }
QTableView::item { border-bottom: 1px solid $line; padding: 8px; }
QListView::item { border-bottom: 1px solid $line; padding: 8px; }
QTableView::item:selected, QListView::item:selected { background: $selected; color: $text; }
QHeaderView { background: transparent; }
QHeaderView::section { background: transparent; color: $muted; border: none; border-bottom: 1px solid $line_strong;
    padding: 9px 8px; font-family: "JetBrains Mono", Consolas; font-size: 11px; }

QTabWidget::pane { border: none; }
QTabBar { background: transparent; }
QTabBar::tab { background: transparent; color: $muted; border: 1px solid transparent; border-bottom: 2px solid transparent;
    padding: 8px 14px; font-family: "JetBrains Mono", Consolas; font-size: 12px; }
QTabBar::tab:hover { color: $text; }
QTabBar::tab:selected { color: $text; border-bottom: 2px solid $seal; }
QTabBar::tab:selected:focus { border: 1px solid $text; border-bottom: 2px solid $seal; border-radius: 4px; }

QScrollArea, QScrollArea > QWidget > QWidget[role="scroll"] { background: transparent; border: none; }
QScrollBar { background: transparent; border: none; }
QScrollBar:vertical { width: 10px; }
QScrollBar:horizontal { height: 10px; }
QScrollBar::handle { background: $line_strong; border-radius: 4px; margin: 1px; }
QScrollBar::handle:vertical { min-height: 28px; }
QScrollBar::handle:horizontal { min-width: 28px; }
QScrollBar::handle:hover { background: $muted; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QMenu { background: $card; border: 1px solid $line_strong; padding: 6px; }
QMenu::item { padding: 7px 22px; border-radius: 6px; }
QMenu::item:selected { background: $selected; }
QMenu::item:disabled { color: $disabled; }
""")

_current = DEFAULT


def name():
    return _current


def color(role, alpha=None):
    """Màu cho những chỗ tự vẽ bằng QPainter."""
    found = QColor(PALETTES[_current][role])
    if alpha is not None:
        found.setAlpha(alpha)
    return found


def load_fonts():
    for path in sorted(paths.asset("fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))


def mono_font(size=11, spacing=0.0):
    """Font cho nhãn nhỏ viết hoa. QSS không giãn chữ được nên phải đặt qua QFont."""
    font = QFont(MONO_FONT)
    font.setPixelSize(size)
    font.setCapitalization(QFont.AllUppercase)
    font.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return font


def _palette(colors):
    palette = QPalette()
    roles = {
        QPalette.Window: "bg", QPalette.WindowText: "text", QPalette.Base: "field", QPalette.Text: "text",
        QPalette.AlternateBase: "card", QPalette.Button: "card", QPalette.ButtonText: "text",
        QPalette.Highlight: "text", QPalette.HighlightedText: "bg", QPalette.PlaceholderText: "muted",
        QPalette.ToolTipBase: "card", QPalette.ToolTipText: "text", QPalette.Mid: "muted",
        QPalette.Link: "text",
    }
    for role, key in roles.items():
        palette.setColor(role, QColor(colors[key]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor(colors["disabled"]))
    return palette


def apply(theme):
    """Đổi theme cho cả app, kể cả cửa sổ đang mở. Tên lạ thì dùng nền tối."""
    global _current
    _current = theme if theme in PALETTES else DEFAULT
    app = QApplication.instance()
    colors = PALETTES[_current]
    # Thanh tiêu đề do Windows vẽ cũng đổi theo
    app.styleHints().setColorScheme(Qt.ColorScheme.Light if _current == "light" else Qt.ColorScheme.Dark)
    app.setPalette(_palette(colors))
    app.setStyleSheet(QSS.substitute(colors))


def setup(theme):
    """Gọi một lần khi khởi động."""
    QApplication.instance().setStyle("Fusion")  # vẽ giống nhau trên mọi bản Windows
    load_fonts()
    apply(theme)
