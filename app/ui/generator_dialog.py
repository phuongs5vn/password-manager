from PySide6.QtWidgets import (QDialog, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QVBoxLayout)

from app import generator


class PasswordGeneratorDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Password Generator")
        self.setFixedSize(300, 200)
        self.setStyleSheet("background-color: #2d2d2d; color: white;")
        layout = QVBoxLayout(self)

        self.length_input = QLineEdit("16")
        self.length_input.setPlaceholderText("Length (e.g. 16)")
        self.result_display = QLineEdit()
        self.result_display.setReadOnly(True)

        self.btn_generate = QPushButton("Generate")
        self.btn_generate.setStyleSheet("background-color: #198754; padding: 5px;")
        self.btn_generate.clicked.connect(self.generate)

        self.btn_use = QPushButton("Use Password")
        self.btn_use.setStyleSheet("background-color: #0d6efd; padding: 5px;")
        self.btn_use.clicked.connect(self.accept)

        layout.addWidget(QLabel("Length:"))
        layout.addWidget(self.length_input)
        layout.addWidget(self.result_display)
        layout.addWidget(self.btn_generate)
        layout.addWidget(self.btn_use)

    def generate(self):
        try:
            length = int(self.length_input.text())
            self.result_display.setText(generator.generate(length))
        except:
            QMessageBox.warning(self, "Error", "Invalid length!")
