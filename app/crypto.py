"""Sinh khóa, mã hóa và giải mã. Chỉ dùng Argon2id và AES-256-GCM có sẵn của cryptography."""
import secrets
import unicodedata

from cryptography.exceptions import InvalidTag  # noqa: F401  (nơi khác lấy từ đây)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

KDF = {"memory_kib": 65536, "iterations": 3, "lanes": 4}
KDF_LIMITS = {"memory_kib": (19 * 1024, 1024 * 1024), "iterations": (1, 20), "lanes": (1, 16)}
KEY_BYTES = 32
SALT_BYTES = 16


def check_kdf(params):
    """Tham số đọc từ file có thể đã bị sửa để làm yếu khóa hoặc làm treo máy."""
    if not isinstance(params, dict):
        raise ValueError("Thiếu tham số sinh khóa.")
    for name, (low, high) in KDF_LIMITS.items():
        value = params.get(name)
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"Tham số sinh khóa không hợp lệ: {name}.")
    return {name: params[name] for name in KDF_LIMITS}


def random_key():
    return secrets.token_bytes(KEY_BYTES)


def random_salt():
    return secrets.token_bytes(SALT_BYTES)


def derive_key(secret: str, salt: bytes, params: dict) -> bytes:
    params = check_kdf(params)
    # NFC: cùng một chữ có dấu nhưng bộ gõ khác nhau vẫn ra cùng một khóa
    data = unicodedata.normalize("NFC", secret).encode("utf-8")
    return Argon2id(
        salt=salt,
        length=KEY_BYTES,
        iterations=params["iterations"],
        lanes=params["lanes"],
        memory_cost=params["memory_kib"],
    ).derive(data)


def seal(key: bytes, plaintext: bytes, aad: bytes) -> bytes:
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, aad)


def open_sealed(key: bytes, blob: bytes, aad: bytes) -> bytes:
    # Báo InvalidTag nếu sai khóa hoặc dữ liệu đã bị sửa
    if len(blob) < 28:  # 12 byte nonce và 16 byte thẻ xác thực
        raise InvalidTag
    return AESGCM(key).decrypt(blob[:12], blob[12:], aad)
