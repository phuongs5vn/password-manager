"""Kịch bản tự điền của từng tài khoản, ví dụ {USERNAME}{TAB}{PASSWORD}."""
import re

ONE_PAGE = "{USERNAME}{TAB}{PASSWORD}"
TWO_PAGES = "{USERNAME}{ENTER}{WAIT_PASSWORD}{PASSWORD}"
ONLY_PASSWORD = "{PASSWORD}"
PRESETS = (("Một trang", ONE_PAGE), ("Hai trang, như Google", TWO_PAGES), ("Chỉ mật khẩu", ONLY_PASSWORD))
COMMANDS = ("USERNAME", "PASSWORD", "TAB", "ENTER", "WAIT_PASSWORD")
MIN_WAIT, MAX_WAIT = 0.5, 10


def parse(text):
    """Đổi thành danh sách (lệnh, số giây). Có gì lạ thì báo ValueError."""
    steps, position = [], 0
    text = text.strip() or ONE_PAGE
    for match in re.finditer(r"\{([^{}]*)\}", text):
        if text[position:match.start()].strip():
            break
        steps.append(_command(match.group(1).strip()))
        position = match.end()
    if text[position:].strip():
        raise ValueError(f"Không hiểu đoạn “{text[position:].strip()[:30]}”. Kịch bản chỉ gồm các lệnh nằm "
                         "trong dấu ngoặc nhọn.")
    names = [name for name, _ in steps]
    if "USERNAME" not in names and "PASSWORD" not in names:
        raise ValueError("Kịch bản phải có {USERNAME} hoặc {PASSWORD}.")
    return tuple(steps)


def _command(text):
    name, _, rest = text.upper().partition(" ")
    if name in COMMANDS and not rest:
        return name, 0
    if name == "WAIT":
        if re.fullmatch(r"\d+(\.\d+)?", rest.strip()) and MIN_WAIT <= float(rest) <= MAX_WAIT:
            return name, float(rest)
        raise ValueError(f"{{WAIT}} cần số giây từ {MIN_WAIT} đến {MAX_WAIT}, ví dụ {{WAIT 2}}.")
    raise ValueError(f"Không có lệnh {{{text[:30]}}}. Các lệnh dùng được: "
                     + ", ".join(f"{{{name}}}" for name in COMMANDS) + ", {WAIT 2}.")
