"""Xuất và nhập dữ liệu."""
import json

from app.vault import Account


def export_json(vault, file_path):
    accounts = vault.accounts()
    with open(file_path, "w", encoding="utf-8") as file:
        json.dump([{name: getattr(a, name) for name in
                    ("title", "username", "password", "category", "note")} for a in accounts],
                  file, indent=4, ensure_ascii=False)
    return len(accounts)


def import_json(vault, file_path):
    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError("Dữ liệu JSON phải là một danh sách tài khoản.")
    accounts = []
    for item in data:
        if not isinstance(item, dict) or not isinstance(item.get("password"), str):
            raise ValueError("Mỗi tài khoản phải có mật khẩu dạng văn bản.")
        accounts.append(Account(**{name: item.get(name) or "" for name in
                                   ("title", "username", "password", "category", "note")}))
    vault.add_many(accounts)
    return len(accounts)
