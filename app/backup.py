import json
import sqlite3

from app.crypto import CryptoManager
from app.paths import DB_PATH


def export_json(file_path):
    conn = sqlite3.connect(DB_PATH)
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT title, username, password, category, note "
            "FROM accounts WHERE is_deleted = 0"
        )
        accounts = cursor.fetchall()
    finally:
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

    return len(export_list)


def import_json(file_path):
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

    return len(rows)
