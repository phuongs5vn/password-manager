from PySide6.QtWidgets import (QCheckBox, QDialog, QLabel, QPushButton, QSpinBox,
                               QVBoxLayout)

from app import generator
from app.ui.secret_edit import SecretLineEdit
from app.ui.theme import button_style

GROUP_LABELS = {"lower": "Chữ thường (a-z)", "upper": "Chữ hoa (A-Z)",
                "digits": "Số (0-9)", "symbols": "Ký hiệu (!@#…)"}


class PasswordGeneratorDialog(QDialog):
    def __init__(self, copy_secret, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sinh mật khẩu")
        self.setMinimumWidth(360)
        self.setStyleSheet("background-color: #2d2d2d; color: white;")
        layout = QVBoxLayout(self)

        self.length_input = QSpinBox()
        self.length_input.setRange(generator.MIN_LENGTH, generator.MAX_LENGTH)
        self.length_input.setValue(generator.DEFAULT_LENGTH)
        self.group_boxes = {}
        for name, label in GROUP_LABELS.items():
            box = QCheckBox(label)
            box.setChecked(True)
            box.toggled.connect(self.generate)
            self.group_boxes[name] = box
        self.length_input.valueChanged.connect(self.generate)

        self.result_display = SecretLineEdit(copy_secret)
        self.result_display.setReadOnly(True)

        self.btn_generate = QPushButton("Sinh mật khẩu khác")
        self.btn_generate.setStyleSheet(button_style("#198754"))
        self.btn_generate.clicked.connect(self.generate)
        self.btn_use = QPushButton("Dùng mật khẩu này")
        self.btn_use.setStyleSheet(button_style("#0d6efd"))
        self.btn_use.clicked.connect(self.accept)

        layout.addWidget(QLabel("Độ dài:"))
        layout.addWidget(self.length_input)
        for box in self.group_boxes.values():
            layout.addWidget(box)
        layout.addWidget(self.result_display)
        layout.addWidget(self.btn_generate)
        layout.addWidget(self.btn_use)
        self.generate()

    def generate(self):
        groups = [name for name, box in self.group_boxes.items() if box.isChecked()]
        self.result_display.setText(
            generator.generate(self.length_input.value(), groups) if groups else "")
        self.result_display.setPlaceholderText("Hãy chọn ít nhất một nhóm ký tự")
        self.btn_use.setEnabled(bool(groups))
        self.btn_generate.setEnabled(bool(groups))
