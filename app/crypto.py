import sqlite3

from cryptography.fernet import Fernet

from app.paths import DB_PATH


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
