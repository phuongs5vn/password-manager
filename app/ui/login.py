import bcrypt
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QLabel, QLineEdit, QMessageBox, QPushButton,
                               QVBoxLayout, QWidget)

from app.ui.dashboard import DashboardView
from app.vault import ConfigManager


class LoginView(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Secure Login")
        self.setFixedSize(400, 200)
        self.setStyleSheet("background-color: #1e1e1e; color: white; font-family: Arial;")
        
        # Biến đếm số lần nhập sai PIN
        self.failed_pin_attempts = 0

        layout = QVBoxLayout(self)
        self.title_label = QLabel("Loading...")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setStyleSheet("font-size: 18px; font-weight: bold;")

        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setStyleSheet("background-color: #2d2d2d; padding: 10px;")
        self.password_input.returnPressed.connect(self.process_auth)

        self.btn_submit = QPushButton("Submit")
        self.btn_submit.setStyleSheet("background-color: #0d6efd; padding: 10px;")
        self.btn_submit.clicked.connect(self.process_auth)

        layout.addWidget(self.title_label)
        layout.addWidget(self.password_input)
        layout.addWidget(self.btn_submit)

        self.check_status()

    def check_status(self):
        # 1. Kiểm tra xem đã có Master Password chưa
        master_hash = ConfigManager.get('master_hash')
        self.has_master = bool(master_hash)

        # 2. Kiểm tra xem có mã PIN không và chưa bị khóa (dưới 5 lần sai)
        self.pin_hash = ConfigManager.get('unlock_pin')
        self.use_pin = bool(self.pin_hash) and self.failed_pin_attempts < 5

        # 3. Hiển thị giao diện tương ứng
        if not self.has_master:
            self.title_label.setText("Create Master Password")
            self.password_input.setPlaceholderText("Set Master Password")
        elif self.use_pin:
            self.title_label.setText("Enter PIN to Unlock")
            self.password_input.setPlaceholderText("6-digit PIN")
        else:
            self.title_label.setText("Login to Vault")
            self.password_input.setPlaceholderText("Master Password")

    def process_auth(self):
        pwd = self.password_input.text()
        if len(pwd) == 0: return

        # Trường hợp 1: Tạo mới Master Pass
        if not self.has_master:
            if len(pwd) < 4:
                QMessageBox.warning(self, "Error", "Password too short!")
                return
            salt = bcrypt.gensalt()
            hashed = bcrypt.hashpw(pwd.encode('utf-8'), salt).decode('utf-8')
            ConfigManager.set('master_hash', hashed)
            QMessageBox.information(self, "Success", "Master Password Created!")
            self.open_dashboard()
            return

        # Trường hợp 2: Đăng nhập bằng PIN
        if self.use_pin:
            if bcrypt.checkpw(pwd.encode('utf-8'), self.pin_hash.encode('utf-8')):
                self.open_dashboard()
            else:
                self.failed_pin_attempts += 1
                remain = 5 - self.failed_pin_attempts
                if remain > 0:
                    QMessageBox.warning(self, "Error", f"Invalid PIN! {remain} attempts left.")
                else:
                    QMessageBox.warning(self, "Locked", "Too many failed PIN attempts! Please use Master Password.")
                    self.check_status() # Chuyển giao diện sang Master Pass
                self.password_input.clear()
                
        # Trường hợp 3: Đăng nhập bằng Master Pass
        else:
            master_hash = ConfigManager.get('master_hash').encode('utf-8')
            if bcrypt.checkpw(pwd.encode('utf-8'), master_hash):
                self.failed_pin_attempts = 0 # Đăng nhập Master thành công thì reset bộ đếm PIN
                self.open_dashboard()
            else:
                QMessageBox.warning(self, "Error", "Invalid Master Password!")
                self.password_input.clear()

    def open_dashboard(self):
        self.dash = DashboardView()
        self.dash.show()
        self.close()
