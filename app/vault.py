import sqlite3

from app.paths import DB_PATH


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
