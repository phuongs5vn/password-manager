import sqlite3

from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView,
                               QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from app.paths import DB_PATH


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
