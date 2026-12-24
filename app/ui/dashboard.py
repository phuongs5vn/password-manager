import sqlite3
import threading
import webbrowser

import keyboard
import pyperclip
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFileDialog,
                               QHBoxLayout, QHeaderView, QLineEdit, QMenu,
                               QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from app import backup
from app.autofill import perform_autofill
from app.crypto import CryptoManager
from app.paths import DB_PATH
from app.ui.account_dialog import AccountDialog
from app.ui.recycle_bin import RecycleBinDialog
from app.ui.settings_dialog import SettingsDialog
from app.vault import ConfigManager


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
        
        from app.ui.login import LoginView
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
            count = backup.export_json(file_path)

            QMessageBox.warning(
                self,
                "Xuất dữ liệu thành công",
                f"Đã xuất {count} tài khoản ra file JSON.\n\n"
                "LƯU Ý BẢO MẬT: File JSON này chứa mật khẩu chưa được mã hóa. "
                "Hãy xóa nó ngay sau khi import vào máy mới!"
            )
        except Exception as error:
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
            count = backup.import_json(file_path)

            QMessageBox.information(
                self,
                "Thành công",
                f"Đã nạp thành công {count} tài khoản vào kho lưu trữ!"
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
            
            threading.Thread(target=perform_autofill, args=(username, password, use_human_typing)).start()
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
