import sys
import sqlite3
import json
import bcrypt
import threading
import time
import string
import random
import pyautogui
import pyperclip
import keyboard
import webbrowser
from PySide6.QtWidgets import QMenu  
from cryptography.fernet import Fernet
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, 
                               QLabel, QLineEdit, QPushButton, QMessageBox, 
                               QTableWidget, QTableWidgetItem, QDialog, QComboBox, 
                               QHeaderView, QCheckBox, QAbstractItemView, QFileDialog)
 
from PySide6.QtCore import Qt, QTimer, QEvent

DB_PATH = "vault.db"

# ==========================================
# 1. DATABASE & ENCRYPTION
# ==========================================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    # Thêm cột url và is_deleted (mặc định là 0 - chưa xóa)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            username TEXT,
            password TEXT NOT NULL,
            url TEXT,
            note TEXT,
            category TEXT,
            is_favorite INTEGER DEFAULT 0,
            is_deleted INTEGER DEFAULT 0
        )
    """)
    
    # Đoạn này xử lý lỗi nếu DB cũ đã tồn tại mà chưa có 2 cột mới
    try:
        cursor.execute("ALTER TABLE accounts ADD COLUMN url TEXT")
        cursor.execute("ALTER TABLE accounts ADD COLUMN is_deleted INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass # Nếu cột đã tồn tại thì bỏ qua lỗi
        
    conn.commit()
    conn.close()

class CryptoManager:
    @staticmethod
    def get_or_create_key():
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM config WHERE key='fernet_key'")
        result = cursor.fetchone()
        if not result:
            key = Fernet.generate_key().decode('utf-8')
            cursor.execute("INSERT INTO config (key, value) VALUES (?, ?)", ('fernet_key', key))
            conn.commit()
        else:
            key = result[0]
        conn.close()
        return Fernet(key.encode('utf-8'))

    @staticmethod
    def encrypt(data):
        return CryptoManager.get_or_create_key().encrypt(data.encode('utf-8')).decode('utf-8')

    @staticmethod
    def decrypt(data):
        return CryptoManager.get_or_create_key().decrypt(data.encode('utf-8')).decode('utf-8')
class ConfigManager:
    @staticmethod
    def get(key, default=""):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM config WHERE key=?", (key,))
        result = cursor.fetchone()
        conn.close()
        return result[0] if result else default

    @staticmethod
    def set(key, value):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)", (key, str(value)))
        conn.commit()
        conn.close()

# ==========================================
# 2. DIALOGS (ADD/EDIT & GENERATOR)
# ==========================================
from PySide6.QtWidgets import QTabWidget, QFormLayout, QInputDialog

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
            chars = string.ascii_letters + string.digits + "!@#$%^&*()"
            pwd = ''.join(random.choice(chars) for _ in range(length))
            self.result_display.setText(pwd)
        except:
            QMessageBox.warning(self, "Error", "Invalid length!")

class AccountDialog(QDialog):
    def __init__(self, parent=None, account_data=None):
        super().__init__(parent)
        self.setWindowTitle("Account Details")
        self.setFixedSize(350, 400)
        self.setStyleSheet("background-color: #2d2d2d; color: white; QLineEdit {background: #1e1e1e; padding:5px;}")
        
        self.account_data = account_data
        layout = QVBoxLayout(self)

        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("Website/App Name")
        
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Username/Email")
        
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Website URL (e.g., https://facebook.com)")
        
        pass_layout = QHBoxLayout()
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Password")
        self.password_input.setEchoMode(QLineEdit.Password)
        self.btn_gen = QPushButton("Gen")
        self.btn_gen.clicked.connect(self.open_generator)
        pass_layout.addWidget(self.password_input)
        pass_layout.addWidget(self.btn_gen)

        self.category_input = QComboBox()
        self.category_input.addItems(["Social", "Email", "Game", "Bank", "Work", "Study"])

        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("Notes")

        self.fav_checkbox = QCheckBox("Mark as Favorite")

        self.btn_save = QPushButton("Save Account")
        self.btn_save.setStyleSheet("background-color: #0d6efd; padding: 8px;")
        self.btn_save.clicked.connect(self.save_data)

        layout.addWidget(QLabel("Title:"))
        layout.addWidget(self.title_input)
        layout.addWidget(QLabel("Website URL:"))  
        layout.addWidget(self.url_input)          
        layout.addWidget(QLabel("Username:"))
        layout.addWidget(self.username_input)
        layout.addWidget(QLabel("Password:"))
        layout.addLayout(pass_layout)
        layout.addWidget(QLabel("Category:"))
        layout.addWidget(self.category_input)
        layout.addWidget(QLabel("Note:"))
        layout.addWidget(self.note_input)
        layout.addWidget(self.fav_checkbox)
        layout.addWidget(self.btn_save)

        if self.account_data:
            self.title_input.setText(self.account_data[1])
            self.username_input.setText(self.account_data[2])
            self.password_input.setText(CryptoManager.decrypt(self.account_data[3]))
            self.note_input.setText(self.account_data[4])
            self.category_input.setCurrentText(self.account_data[5])
            self.fav_checkbox.setChecked(bool(self.account_data[6]))

    def open_generator(self):
        dlg = PasswordGeneratorDialog(self)
        if dlg.exec():
            self.password_input.setText(dlg.result_display.text())
            self.password_input.setEchoMode(QLineEdit.Normal)

    def save_data(self):
        title = self.title_input.text()
        username = self.username_input.text()
        url = self.url_input.text() # Lấy text từ ô URL
        password = self.password_input.text()
        
        if not title or not password:
            QMessageBox.warning(self, "Error", "Title and Password are required!")
            return

        enc_password = CryptoManager.encrypt(password)
        note = self.note_input.text()
        cat = self.category_input.currentText()
        fav = 1 if self.fav_checkbox.isChecked() else 0

        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        if self.account_data:
            cursor.execute("UPDATE accounts SET title=?, username=?, password=?, url=?, note=?, category=?, is_favorite=? WHERE id=?",
                           (title, username, enc_password, url, note, cat, fav, self.account_data[0]))
        else:
            cursor.execute("INSERT INTO accounts (title, username, password, url, note, category, is_favorite) VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (title, username, enc_password, url, note, cat, fav))
        conn.commit()
        conn.close()
        self.accept()
class RecycleBinDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Recycle Bin")
        self.setFixedSize(500, 350)
        self.setStyleSheet("background-color: #2d2d2d; color: white; QTableWidget {background-color: #1e1e1e;}")
        
        layout = QVBoxLayout(self)
        
        # Bảng hiển thị đồ trong thùng rác
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["ID", "Title", "Username"])
        self.table.hideColumn(0)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        
        # Khu vực nút bấm
        btn_layout = QHBoxLayout()
        self.btn_restore = QPushButton("♻️ Restore")
        self.btn_restore.setStyleSheet("background-color: #198754; padding: 8px;")
        self.btn_restore.clicked.connect(self.restore_account)
        
        self.btn_delete = QPushButton("❌ Delete Permanently")
        self.btn_delete.setStyleSheet("background-color: #dc3545; padding: 8px;")
        self.btn_delete.clicked.connect(self.delete_permanently)
        
        self.btn_empty = QPushButton("🗑️ Empty Bin")
        self.btn_empty.setStyleSheet("background-color: #ffc107; color: black; padding: 8px;")
        self.btn_empty.clicked.connect(self.empty_bin)
        
        btn_layout.addWidget(self.btn_restore)
        btn_layout.addWidget(self.btn_delete)
        btn_layout.addWidget(self.btn_empty)
        
        layout.addWidget(self.table)
        layout.addLayout(btn_layout)
        
        self.load_data()
        
    def load_data(self):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT id, title, username FROM accounts WHERE is_deleted = 1")
        rows = cursor.fetchall()
        conn.close()
        
        self.table.setRowCount(0)
        for row in rows:
            r_idx = self.table.rowCount()
            self.table.insertRow(r_idx)
            self.table.setItem(r_idx, 0, QTableWidgetItem(str(row[0])))
            self.table.setItem(r_idx, 1, QTableWidgetItem(row[1]))
            self.table.setItem(r_idx, 2, QTableWidgetItem(row[2]))
            
    def restore_account(self):
        selected = self.table.currentRow()
        if selected < 0: return
        acc_id = self.table.item(selected, 0).text()
        
        conn = sqlite3.connect(DB_PATH)
        conn.execute("UPDATE accounts SET is_deleted = 0 WHERE id=?", (acc_id,))
        conn.commit()
        conn.close()
        self.load_data()
        
    def delete_permanently(self):
        selected = self.table.currentRow()
        if selected < 0: return
        acc_id = self.table.item(selected, 0).text()
        reply = QMessageBox.question(self, "Confirm", "Delete this FOREVER? Cannot be undone.", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            conn = sqlite3.connect(DB_PATH)
            conn.execute("DELETE FROM accounts WHERE id=?", (acc_id,)) # Lệnh DELETE thật sự
            conn.commit()
            conn.close()
            self.load_data()
            
    def empty_bin(self):
        reply = QMessageBox.question(self, "Confirm", "Empty EVERYTHING in the bin?", QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            conn = sqlite3.connect(DB_PATH)
            conn.execute("DELETE FROM accounts WHERE is_deleted = 1")
            conn.commit()
            conn.close()
            self.load_data()

# ==========================================
# 3. DASHBOARD VIEW (MAIN APP)
# ==========================================
class DashboardView(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Cai' dell' ma'")
        self.resize(800, 500)
        

        layout = QVBoxLayout(self)

        # Top Bar: Search, Settings, Recycle Bin & Add
        top_layout = QHBoxLayout()
        
        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("Search accounts...")
        self.search_bar.textChanged.connect(self.load_data)
        
        # Nút Settings ĐẶT Ở ĐÂY MỚI ĐÚNG
        self.btn_settings = QPushButton("⚙️ Settings")
        self.btn_settings.setStyleSheet("background-color: #444; font-weight: bold; padding: 8px;")
        self.btn_settings.clicked.connect(self.open_settings)

        self.btn_bin = QPushButton("🗑️ Recycle Bin")
        self.btn_bin.setStyleSheet("background-color: #6c757d; font-weight: bold; padding: 8px;")
        self.btn_bin.clicked.connect(self.open_recycle_bin)
        
        self.btn_add = QPushButton("+ Add Account")
        self.btn_add.setStyleSheet("background-color: #198754; font-weight: bold; padding: 8px;")
        self.btn_add.clicked.connect(self.add_account)


        # Gắn vào layout
        top_layout.addWidget(self.search_bar)
        top_layout.addWidget(self.btn_settings) 
        top_layout.addWidget(self.btn_bin)
        top_layout.addWidget(self.btn_add)

       # Table
        self.table = QTableWidget()
        self.table.setColumnCount(  6) # Tăng lên 6 cột
        self.table.setHorizontalHeaderLabels(["ID", "Title", "Username", "Category", "Favorite", "Note"])
        
        
        
        # Tùy chỉnh kích thước từng cột
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)            # ID (sẽ bị ẩn)
        header.setSectionResizeMode(1, QHeaderView.Stretch)            # Title dãn đều
        header.setSectionResizeMode(2, QHeaderView.Stretch)            # Username dãn đều
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)   # Category vừa với chữ
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)   # Favorite nhỏ lại vừa với ngôi sao
        header.setSectionResizeMode(5, QHeaderView.Stretch)            # Note dãn đều chiếm phần còn lại

        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.hideColumn(0) # Hide ID column
        self.table.itemDoubleClicked.connect(self.edit_account)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_context_menu)

        # Action Buttons
        action_layout = QHBoxLayout()
        self.btn_copy_user = QPushButton("Copy Username")
        self.btn_copy_pass = QPushButton("Copy Password")
        self.btn_autofill = QPushButton("Auto Fill (3s Delay)")
        self.btn_delete = QPushButton("Delete")
        self.btn_delete.setStyleSheet("background-color: #dc3545;")

        self.btn_copy_user.clicked.connect(lambda: self.action_handler('copy_user'))
        self.btn_copy_pass.clicked.connect(lambda: self.action_handler('copy_pass'))
        self.btn_autofill.clicked.connect(lambda: self.action_handler('autofill'))
        self.btn_delete.clicked.connect(lambda: self.action_handler('delete'))

        action_layout.addWidget(self.btn_copy_user)
        action_layout.addWidget(self.btn_copy_pass)
        action_layout.addWidget(self.btn_autofill)
        action_layout.addWidget(self.btn_delete)

        layout.addLayout(top_layout)
        layout.addWidget(self.table)
        layout.addLayout(action_layout)

        self.load_data()
        self.setup_hotkeys()

        # --- THIẾT LẬP AUTO-LOCK ---
        self.is_auto_lock = ConfigManager.get('auto_lock', '1') == '1' # Mặc định là Bật (1)
        self.inactivity_timer = QTimer(self)
        self.inactivity_timer.setInterval(200000) # 3 phút = 180,000 milliseconds
        self.inactivity_timer.timeout.connect(self.lock_app)
        
        if self.is_auto_lock:
            self.inactivity_timer.start()
            # Theo dõi mọi sự kiện trên toàn bộ ứng dụng
            QApplication.instance().installEventFilter(self)
    def eventFilter(self, obj, event):
        # Reset đồng hồ nếu có thao tác chuột/phím
        if event.type() in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.KeyPress):
            if self.is_auto_lock:
                self.inactivity_timer.start()
        return super().eventFilter(obj, event)

    def lock_app(self):
        # Khóa app khi hết giờ
        self.inactivity_timer.stop()
        QApplication.instance().removeEventFilter(self)
        
        self.login_window = LoginView()
        self.login_window.show()
        self.close()
    def setup_hotkeys(self):
        try:
            keyboard.add_hotkey('ctrl+shift+a', lambda: self.action_handler('autofill'))
        except:
            pass # Ignore if no admin rights for global hotkeys
    
    def show_context_menu(self, position):
        selected = self.table.currentRow()
        if selected < 0:
            return # Nếu chưa chọn dòng nào thì không hiện menu
            
        menu = QMenu()
        open_action = menu.addAction("Open Website")
        
        # Hiển thị menu tại đúng vị trí trỏ chuột
        action = menu.exec(self.table.viewport().mapToGlobal(position))
        
        if action == open_action:
            # Lấy ID của dòng đang chọn
            acc_id = self.table.item(selected, 0).text()
            
            # Vào SQLite móc cột url ra
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT url FROM accounts WHERE id=?", (acc_id,))
            result = cursor.fetchone()
            conn.close()
            
            if result and result[0]:
                url = result[0]
                # Nếu người dùng nhập thiếu https:// thì mình tự bù vào cho nó khỏi lỗi
                if not url.startswith('http://') and not url.startswith('https://'):
                    url = 'https://' + url
                
                webbrowser.open(url)
            else:
                QMessageBox.information(self, "Info", "Tài khoản này chưa có URL!")

    def load_data(self):
        search_query = self.search_bar.text().lower()
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        # Thêm 'note' vào câu truy vấn
        cursor.execute("SELECT id, title, username, category, is_favorite, note FROM accounts WHERE is_deleted = 0 ORDER BY is_favorite DESC, title ASC")
        rows = cursor.fetchall()
        conn.close()

        self.table.setRowCount(0)
        for row in rows:
            if search_query in row[1].lower() or search_query in row[2].lower():
                r_idx = self.table.rowCount()
                self.table.insertRow(r_idx)
                self.table.setItem(r_idx, 0, QTableWidgetItem(str(row[0])))
                self.table.setItem(r_idx, 1, QTableWidgetItem(row[1]))
                self.table.setItem(r_idx, 2, QTableWidgetItem(row[2]))
                self.table.setItem(r_idx, 3, QTableWidgetItem(row[3]))
                
                # Cột Favorite
                fav_text = "⭐" if row[4] else ""
                # Căn giữa ngôi sao cho đẹp
                fav_item = QTableWidgetItem(fav_text)
                fav_item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(r_idx, 4, fav_item)
                
                # Cột Note
                note_text = row[5] if row[5] else ""
                self.table.setItem(r_idx, 5, QTableWidgetItem(note_text))

    def add_account(self):
        dlg = AccountDialog(self)
        if dlg.exec():
            self.load_data()

    def open_settings(self):
        dialog = SettingsDialog(self)
        dialog.btn_export.clicked.connect(self.export_data)
        dialog.btn_import.clicked.connect(self.import_data)
        dialog.exec()

    def export_data(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Xuất dữ liệu",
            "Vault_Export.json",
            "JSON Files (*.json)"
        )

        if not file_path:
            return

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute(
                "SELECT title, username, password, category, note "
                "FROM accounts WHERE is_deleted = 0"
            )
            accounts = cursor.fetchall()
            conn.close()

            export_list = []
            for account in accounts:
                export_list.append({
                    "title": account[0],
                    "username": account[1],
                    "password": CryptoManager.decrypt(account[2]),
                    "category": account[3],
                    "note": account[4]
                })

            with open(file_path, "w", encoding="utf-8") as export_file:
                json.dump(export_list, export_file, indent=4, ensure_ascii=False)

            QMessageBox.warning(
                self,
                "Xuất dữ liệu thành công",
                f"Đã xuất {len(export_list)} tài khoản ra file JSON.\n\n"
                "LƯU Ý BẢO MẬT: File JSON này chứa mật khẩu chưa được mã hóa. "
                "Hãy xóa nó ngay sau khi import vào máy mới!"
            )
        except Exception as error:
            if "conn" in locals():
                conn.close()
            QMessageBox.critical(
                self,
                "Lỗi Export",
                f"Đã xảy ra lỗi khi xuất file:\n{error}"
            )

    def import_data(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Nhập dữ liệu",
            "",
            "JSON Files (*.json)"
        )

        if not file_path:
            return

        try:
            with open(file_path, "r", encoding="utf-8") as import_file:
                data = json.load(import_file)

            if not isinstance(data, list):
                raise ValueError("Dữ liệu JSON phải là một danh sách tài khoản.")

            rows = []
            for item in data:
                if not isinstance(item, dict) or not isinstance(item.get("password"), str):
                    raise ValueError("Mỗi tài khoản phải có mật khẩu dạng văn bản.")

                rows.append((
                    item.get("title", ""),
                    item.get("username", ""),
                    CryptoManager.encrypt(item["password"]),
                    item.get("category", ""),
                    item.get("note", "")
                ))

            conn = sqlite3.connect(DB_PATH)
            try:
                conn.executemany(
                    "INSERT INTO accounts (title, username, password, category, note) "
                    "VALUES (?, ?, ?, ?, ?)",
                    rows
                )
                conn.commit()
            finally:
                conn.close()

            QMessageBox.information(
                self,
                "Thành công",
                f"Đã nạp thành công {len(rows)} tài khoản vào kho lưu trữ!"
            )
            self.load_data()
        except Exception as error:
            QMessageBox.critical(
                self,
                "Lỗi Import",
                f"File không hợp lệ hoặc lỗi trong quá trình nạp:\n{error}"
            )

    def edit_account(self):
        selected = self.table.currentRow()
        if selected < 0: return
        acc_id = self.table.item(selected, 0).text()

        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM accounts WHERE id=?", (acc_id,))
        data = cursor.fetchone()
        conn.close()

        dlg = AccountDialog(self, data)
        if dlg.exec():
            self.load_data()

    def action_handler(self, action):
        selected = self.table.currentRow()
        if selected < 0:
            QMessageBox.warning(self, "Warning", "Please select an account first!")
            return
            
        acc_id = self.table.item(selected, 0).text()
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT username, password FROM accounts WHERE id=?", (acc_id,))
        data = cursor.fetchone()
        conn.close()

        username = data[0]
        password = CryptoManager.decrypt(data[1])

        if action == 'copy_user':
            pyperclip.copy(username)
            QMessageBox.information(self, "Copied", "Username copied to clipboard!")
        elif action == 'copy_pass':
            pyperclip.copy(password)
            QTimer.singleShot(20000, lambda: pyperclip.copy("")) # Tự xóa clipboard sau 20s
            QMessageBox.information(self, "Copied", "Password copied! Clipboard will clear in 20s.")
        elif action == 'autofill':
            self.showMinimized() 
            
            # Kiểm tra xem user có bật tính năng Human Typing không
            use_human_typing = ConfigManager.get('human_typing', '0') == '1'
            
            def perform_autofill():
                time.sleep(3) 
                if use_human_typing:
                    # Gõ kiểu con người (chậm, có delay)
                    for char in username:
                        pyautogui.write(char)
                        time.sleep(random.uniform(0.02, 0.1))
                    pyautogui.press('tab')
                    for char in password:
                        pyautogui.write(char)
                        time.sleep(random.uniform(0.02, 0.1))
                else:
                    # Gõ kiểu máy (nhanh nạp tức thì)
                    pyautogui.write(username)
                    pyautogui.press('tab')
                    pyautogui.write(password)
                    
            threading.Thread(target=perform_autofill).start()
        elif action == 'delete':
            reply = QMessageBox.question(self, "Confirm", "Move this account to Recycle Bin?", QMessageBox.Yes | QMessageBox.No)
            if reply == QMessageBox.Yes:
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                # THAY ĐỔI Ở ĐÂY: Dùng UPDATE thay vì DELETE
                cursor.execute("UPDATE accounts SET is_deleted = 1 WHERE id=?", (acc_id,))
                conn.commit()
                conn.close()
                self.load_data()
    def open_recycle_bin(self):
        dlg = RecycleBinDialog(self)
        dlg.exec()
        self.load_data() # Khi đóng thùng rác, load lại bảng chính đề phòng user vừa Restore tài khoản
# ==========================================
# 4. LOGIN VIEW (ENTRY)
# ==========================================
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
# ==========================================
# 5. MAIN EXECUTION
# ==========================================
if __name__ == "__main__":
    init_db()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True) 
    
    # --- ÁP DỤNG THEME GLOBAL CHUẨN XỊN ---
    current_theme = ConfigManager.get('theme', 'Dark Mode')
    
    if current_theme == 'Light Mode':
        app.setStyleSheet("""
            QWidget { background-color: #f4f6f9; color: #333333; font-family: 'Segoe UI', Arial; }
            QTableWidget { background-color: #ffffff; gridline-color: #e0e0e0; color: #000000; border: 1px solid #ccc; border-radius: 5px; selection-background-color: #cce5ff; selection-color: #000;}
            QHeaderView::section { background-color: #e9ecef; color: #495057; font-weight: bold; padding: 6px; border: none; border-bottom: 2px solid #dee2e6; }
            QLineEdit, QComboBox { background-color: #ffffff; padding: 8px; border: 1px solid #ced4da; color: #333; border-radius: 4px; }
            QLineEdit:focus, QComboBox:focus { border: 1px solid #0d6efd; }
            QPushButton { background-color: #e9ecef; color: #333; padding: 8px; border-radius: 4px; border: 1px solid #ccc; font-weight: bold; }
            QPushButton:hover { background-color: #d3d9df; }
            QDialog { background-color: #ffffff; }
        """)
    else:
        app.setStyleSheet("""
            QWidget { background-color: #1e1e1e; color: #ffffff; font-family: 'Segoe UI', Arial; }
            QTableWidget { background-color: #2b2b2b; gridline-color: #444; color: #ffffff; border: 1px solid #444; border-radius: 5px; selection-background-color: #0d6efd; }
            QHeaderView::section { background-color: #333333; color: #dddddd; font-weight: bold; padding: 6px; border: none; border-bottom: 2px solid #555; }
            QLineEdit, QComboBox { background-color: #2b2b2b; padding: 8px; border: 1px solid #555; color: #ffffff; border-radius: 4px; }
            QLineEdit:focus, QComboBox:focus { border: 1px solid #0d6efd; }
            QPushButton { background-color: #444444; color: #ffffff; padding: 8px; border-radius: 4px; border: none; font-weight: bold; }
            QPushButton:hover { background-color: #555555; }
            QDialog { background-color: #1e1e1e; }
        """)
    # --------------------------------------
    
    login = LoginView()
    login.show()
    sys.exit(app.exec())
