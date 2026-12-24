"""Sinh mật khẩu ngẫu nhiên bằng bộ sinh số an toàn của hệ điều hành."""
import secrets
import string

GROUPS = {
    "lower": string.ascii_lowercase,
    "upper": string.ascii_uppercase,
    "digits": string.digits,
    "symbols": "!@#$%^&*()-_=+",
}
MIN_LENGTH = 8
MAX_LENGTH = 128
DEFAULT_LENGTH = 20


def generate(length=DEFAULT_LENGTH, groups=tuple(GROUPS)):
    """Sinh mật khẩu có ít nhất một ký tự của mỗi nhóm đã chọn."""
    if not MIN_LENGTH <= length <= MAX_LENGTH:
        raise ValueError(f"Độ dài phải từ {MIN_LENGTH} đến {MAX_LENGTH}.")
    if not groups:
        raise ValueError("Hãy chọn ít nhất một nhóm ký tự.")
    pools = [GROUPS[name] for name in groups]
    everything = "".join(pools)
    chars = [secrets.choice(pool) for pool in pools]
    chars += [secrets.choice(everything) for _ in range(length - len(chars))]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)
