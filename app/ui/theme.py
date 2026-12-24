LIGHT = """
QWidget { background-color: #f4f6f9; color: #333333; font-family: 'Segoe UI', Arial; }
QTableWidget { background-color: #ffffff; gridline-color: #e0e0e0; color: #000000; border: 1px solid #ccc; border-radius: 5px; selection-background-color: #cce5ff; selection-color: #000;}
QHeaderView::section { background-color: #e9ecef; color: #495057; font-weight: bold; padding: 6px; border: none; border-bottom: 2px solid #dee2e6; }
QLineEdit, QComboBox { background-color: #ffffff; padding: 8px; border: 1px solid #ced4da; color: #333; border-radius: 4px; }
QLineEdit:focus, QComboBox:focus { border: 1px solid #0d6efd; }
QPushButton { background-color: #e9ecef; color: #333; padding: 8px; border-radius: 4px; border: 1px solid #ccc; font-weight: bold; }
QPushButton:hover { background-color: #d3d9df; }
QDialog { background-color: #ffffff; }
"""

DARK = """
QWidget { background-color: #1e1e1e; color: #ffffff; font-family: 'Segoe UI', Arial; }
QTableWidget { background-color: #2b2b2b; gridline-color: #444; color: #ffffff; border: 1px solid #444; border-radius: 5px; selection-background-color: #0d6efd; }
QHeaderView::section { background-color: #333333; color: #dddddd; font-weight: bold; padding: 6px; border: none; border-bottom: 2px solid #555; }
QLineEdit, QComboBox { background-color: #2b2b2b; padding: 8px; border: 1px solid #555; color: #ffffff; border-radius: 4px; }
QLineEdit:focus, QComboBox:focus { border: 1px solid #0d6efd; }
QPushButton { background-color: #444444; color: #ffffff; padding: 8px; border-radius: 4px; border: none; font-weight: bold; }
QPushButton:hover { background-color: #555555; }
QDialog { background-color: #1e1e1e; }
"""


# Ô đánh dấu mặc định của Windows chìm hẳn vào nền sáng nên phải tự vẽ
CHECKBOX = """
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid #8a8a8a; border-radius: 3px; }
QCheckBox::indicator:checked { background-color: #0d6efd; border-color: #0d6efd; }
"""


def stylesheet(name):
    return (LIGHT if name == "light" else DARK) + CHECKBOX


def button_style(color):
    """Nút có màu riêng, và xám đi khi đang tắt."""
    return (f"QPushButton {{ background-color: {color}; color: white; padding: 8px; font-weight: bold; }}"
            "QPushButton:disabled { background-color: #3a3a3a; color: #8a8a8a; }")
