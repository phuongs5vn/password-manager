import bcrypt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout,
                               QInputDialog, QLineEdit, QMessageBox, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)

from app.vault import ConfigManager


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setFixedSize(400, 300)
        self.setStyleSheet("background-color: #2d2d2d; color: white;")
        
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.setStyleSheet("QTabBar::tab { background: #1e1e1e; padding: 10px; } QTabBar::tab:selected { background: #0d6efd; }")
        
        # --- Tab 1: Appearance (Theme) ---
        tab_appearance = QWidget()
        app_layout = QFormLayout(tab_appearance)
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["Dark Mode", "Light Mode"])
        
        # Load current theme setting
        current_theme = ConfigManager.get('theme', 'Dark Mode')
        self.theme_combo.setCurrentText(current_theme)
        app_layout.addRow("Application Theme:", self.theme_combo)
        
        # --- Tab 2: Auto Fill ---
        tab_autofill = QWidget()
        auto_layout = QFormLayout(tab_autofill)
        self.human_typing_cb = QCheckBox("Enable Human Typing Effect")
        
        # Load current typing setting
        is_human = ConfigManager.get('human_typing', '0')
        self.human_typing_cb.setChecked(is_human == '1')
        auto_layout.addRow("", self.human_typing_cb)


        # xuất file
        self.btn_export = QPushButton("📤 Xuất dữ liệu (Export JSON)")
        self.btn_export.setStyleSheet("""
            QPushButton {
                background-color: #2d2d2d; 
                color: white; 
                padding: 8px; 
                border-radius: 4px;
                border: 1px solid #555;
            }
            QPushButton:hover { background-color: #404040; }
        """)
        layout.addWidget(self.btn_export)

        self.btn_import = QPushButton("📥 Nhập dữ liệu (Import JSON)")
        self.btn_import.setStyleSheet("""
            QPushButton {
                background-color: #2d2d2d;
                color: white;
                padding: 8px;
                border-radius: 4px;
                border: 1px solid #555;
            }
            QPushButton:hover { background-color: #404040; }
        """)
        layout.addWidget(self.btn_import)


        
        # --- Tab 3: Security (PIN) ---
        tab_security = QWidget()
        sec_layout = QVBoxLayout(tab_security)
        
        self.btn_set_pin = QPushButton("Set / Change Unlock PIN")
        self.btn_set_pin.setStyleSheet("background-color: #198754; padding: 8px; color: white; font-weight: bold;")
        self.btn_set_pin.clicked.connect(self.set_pin)
        
        # --- CHÈN THÊM NÚT XÓA PIN TẠI ĐÂY ---
        self.btn_remove_pin = QPushButton("Remove PIN (Use Master Password)")
        self.btn_remove_pin.setStyleSheet("background-color: #dc3545; padding: 8px; color: white; font-weight: bold; margin-top: 10px;")
        self.btn_remove_pin.clicked.connect(self.remove_pin)
        
        sec_layout.addWidget(self.btn_set_pin)
        sec_layout.addWidget(self.btn_remove_pin)
        # --- CHÈN THÊM ĐOẠN NÀY ĐỂ TẠO CHECKBOX AUTO-LOCK ---
        self.auto_lock_cb = QCheckBox("Enable Auto-Lock (3 mins inactivity)")
        self.auto_lock_cb.setStyleSheet("margin-top: 15px; font-weight: bold;")
        is_autolock = ConfigManager.get('auto_lock', '1')
        self.auto_lock_cb.setChecked(is_autolock == '1')
        sec_layout.addWidget(self.auto_lock_cb)
        # --------------------------------------------------
        sec_layout.addStretch() # Ép 2 nút này dồn lên trên cùng cho đẹp

     

        tabs.addTab(tab_appearance, "Appearance")
        tabs.addTab(tab_autofill, "Auto Fill")
        tabs.addTab(tab_security, "Security")
        
        # Nút Save
        self.btn_save = QPushButton("Save Settings")
        self.btn_save.setStyleSheet("background-color: #0d6efd; padding: 10px; font-weight: bold;")
        self.btn_save.clicked.connect(self.save_settings)
        
        layout.addWidget(tabs)
        layout.addWidget(self.btn_save)

    def set_pin(self):
        pin, ok = QInputDialog.getText(self, "Setup PIN", "Enter 6-digit PIN:", QLineEdit.Password)
        if ok and pin.isdigit() and len(pin) >= 4:
            salt = bcrypt.gensalt()
            hashed_pin = bcrypt.hashpw(pin.encode('utf-8'), salt).decode('utf-8')
            ConfigManager.set('unlock_pin', hashed_pin)
            QMessageBox.information(self, "Success", "PIN updated successfully!")
        elif ok:
            QMessageBox.warning(self, "Error", "PIN must be at least 4 digits.")

    def save_settings(self):
        ConfigManager.set('theme', self.theme_combo.currentText())
        ConfigManager.set('human_typing', '1' if self.human_typing_cb.isChecked() else '0')
        ConfigManager.set('auto_lock', '1' if self.auto_lock_cb.isChecked() else '0')
        QMessageBox.information(self, "Saved", "Settings saved! Theme changes will apply on restart.")
        self.accept()
    def remove_pin(self):
        # Xác nhận lại cho chắc, lỡ bấm nhầm
        reply = QMessageBox.question(self, "Confirm", "Are you sure you want to disable PIN unlock?", QMessageBox.Yes | QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            # Ghi đè mã PIN thành chuỗi rỗng
            ConfigManager.set('unlock_pin', '')
            QMessageBox.information(self, "Success", "PIN removed! You will now use your Master Password to login.")
