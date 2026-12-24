import sqlite3

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QVBoxLayout)

from app.crypto import CryptoManager
from app.paths import DB_PATH
from app.ui.generator_dialog import PasswordGeneratorDialog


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
