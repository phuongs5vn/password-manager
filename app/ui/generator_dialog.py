from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QSpinBox

from app import generator
from app.ui.secret_edit import SecretLineEdit
from app.ui.widgets import Dialog, button, label

GROUP_LABELS = {"lower": "Chữ thường (a-z)", "upper": "Chữ hoa (A-Z)",
                "digits": "Số (0-9)", "symbols": "Ký hiệu (!@#…)"}


class PasswordGeneratorDialog(Dialog):
    def __init__(self, copy_secret, parent=None):
        super().__init__("Sinh mật khẩu", parent)
        layout = self.body

        self.length_input = QSpinBox()
        self.length_input.setButtonSymbols(QSpinBox.NoButtons)  # đổi bằng phím lên xuống
        self.length_input.setRange(generator.MIN_LENGTH, generator.MAX_LENGTH)
        self.length_input.setValue(generator.DEFAULT_LENGTH)
        self.group_boxes = {}
        for name, text in GROUP_LABELS.items():
            box = QCheckBox(text)
            box.setChecked(True)
            box.toggled.connect(self.generate)
            self.group_boxes[name] = box
        self.length_input.valueChanged.connect(self.generate)

        self.result_display = SecretLineEdit(copy_secret)
        self.result_display.setReadOnly(True)

        self.btn_generate = button("Sinh mật khẩu khác", self.generate)
        self.btn_use = button("Dùng mật khẩu này", self.accept, "primary")
        self.btn_use.setDefault(True)
        buttons = QHBoxLayout()
        buttons.addWidget(self.btn_generate)
        buttons.addWidget(self.btn_use)

        layout.addWidget(label("Độ dài", "muted"))
        layout.addWidget(self.length_input)
        for box in self.group_boxes.values():
            layout.addWidget(box)
        layout.addWidget(self.result_display)
        layout.addSpacing(6)
        layout.addLayout(buttons)
        self.generate()

    def generate(self):
        groups = [name for name, box in self.group_boxes.items() if box.isChecked()]
        self.result_display.setText(
            generator.generate(self.length_input.value(), groups) if groups else "")
        self.result_display.setPlaceholderText("Hãy chọn ít nhất một nhóm ký tự")
        self.btn_use.setEnabled(bool(groups))
        self.btn_generate.setEnabled(bool(groups))
