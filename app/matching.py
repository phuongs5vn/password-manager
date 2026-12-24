"""Tìm tài khoản hợp với cửa sổ đang mở. Toàn hàm thuần, không chạm vào Windows."""
import re
import unicodedata
from collections import Counter, namedtuple
from enum import Enum
from urllib.parse import urlsplit

BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "browser.exe",
            "chromium.exe", "arc.exe", "zen.exe", "librewolf.exe", "waterfox.exe"}
# Trang thẻ mới có ô tìm kiếm của chính trình duyệt
NEW_TAB_HOSTS = {"ntp.msn.com"}
# Chương trình đứng tên chung cho mọi app từ Microsoft Store, nên không ghi nhớ được
SHARED_PROGRAMS = {"", "applicationframehost.exe"}
BROWSER_NAMES = re.compile(r"\s+[-–—]\s+(google chrome|microsoft edge|mozilla firefox|brave|opera|vivaldi|"
                           r"cốc cốc|chromium)\s*$", re.IGNORECASE)
MIN_WORD = 3
# Phần đuôi hai nhãn hay gặp, để lấy đúng "vietcombank" từ vietcombank.com.vn
SECOND_LEVEL = {"com", "net", "org", "edu", "gov", "co", "ac", "io"}

Found = namedtuple("Found", "kind accounts")


class Kind(Enum):
    SURE = "điền ngay"
    ASK = "hỏi lại bằng bảng chọn"
    NONE = "không có gì khớp"


# --------------------------------------------------------------------- địa chỉ

def _site(url):
    """(https hay không, tên miền) của một địa chỉ web, None nếu không phải."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").rstrip(".")
        host = host.encode("idna").decode() if not host.isascii() else host
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    return parts.scheme == "https", host


def _saved_site(url):
    url = url.strip()
    if url and "://" not in url:
        url = "https://" + url
    site = _site(url)
    if site is None:
        return None
    return site[0], site[1].removeprefix("www.")


def site_name(url):
    """Tên miền để hiện cho người dùng. Trang không mã hóa thì nói rõ."""
    site = _site(url) if "://" in url else _saved_site(url)
    if site is None:
        return ""
    return site[1] if site[0] else f"http://{site[1]} (không mã hóa)"


def url_matches(saved, page):
    """So theo từng phần của tên miền. Đã lưu https mà trang là http thì không khớp."""
    saved, page = _saved_site(saved), _site(page)
    if saved is None or page is None or (saved[0] and not page[0]):
        return False
    return page[1] == saved[1] or page[1].endswith("." + saved[1])


def same_site(first, second):
    """Cùng giao thức và cùng tên miền."""
    return bool(first) and _site(first) is not None and _site(first) == _site(second)


def origin(url):
    """Phần địa chỉ đáng lưu vào tài khoản: giao thức và tên miền."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname}"


def account_urls(account):
    return [url for url in (account.url, *account.extra_urls) if url.strip()]


def account_matches(account, page):
    return any(url_matches(url, page) for url in account_urls(account))


def is_web(url):
    return _site(url) is not None


def is_browser_ui(field, program):
    """Ô đang chọn thuộc về trình duyệt chứ không phải trang web: thanh địa chỉ, ô tìm kiếm, thẻ mới."""
    if field is None or not field.known:
        return False
    if field.is_address_bar:
        return True
    if program not in BROWSERS:
        return False
    if not field.in_page:
        return True
    site = _site(field.url)
    if site is not None:
        return site[1] in NEW_TAB_HOSTS
    return bool(field.url) and not field.url.startswith("file:")  # chrome://, edge://, about:


# --------------------------------------------------------------------- tiêu đề

def plain_text(text):
    """Chữ thường, không dấu."""
    plain = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return "".join(char for char in plain if not unicodedata.combining(char))


def _words(text):
    return {word for word in re.split(r"[\W_]+", plain_text(text)) if len(word) >= MIN_WORD}


def _main_part(url):
    """Phần chính của tên miền: facebook từ www.facebook.com, google từ accounts.google.com."""
    site = _saved_site(url)
    if site is None:
        return ""
    labels = site[1].split(".")
    if len(labels) > 2 and labels[-2] in SECOND_LEVEL and len(labels[-1]) == 2:
        labels = labels[:-1]
    return labels[-2] if len(labels) > 1 else labels[0]


def title_score(account, title):
    """Số từ của tài khoản có mặt nguyên vẹn trong tiêu đề. 0 là không khớp."""
    title = title.replace("\u200b", "")  # tiêu đề của Edge có ký tự vô hình
    words = _words(BROWSER_NAMES.sub("", title))
    names = _words(account.title)
    for url in account_urls(account):
        names |= _words(_main_part(url))
    return len(names & words)


# ---------------------------------------------------------------- chọn tài khoản

def find(accounts, title, program, url=""):
    """Tài khoản hợp với cửa sổ, và có nên điền ngay không. Bỏ qua thùng rác."""
    accounts = [account for account in accounts if not account.is_deleted]
    scores = Counter({a.id: title_score(a, title) for a in accounts})
    by_title = sorted((a for a in accounts if scores[a.id]), key=lambda a: -scores[a.id])
    if is_web(url):
        matched = [a for a in accounts if account_matches(a, url)]
        if matched:
            return Found(Kind.SURE if len(matched) == 1 else Kind.ASK, matched)
        # Tài khoản đã khai địa chỉ mà không khớp thì không gợi ý, dù tiêu đề có giống:
        # trang giả mạo tự đặt được tiêu đề
        by_title = [a for a in by_title if not account_urls(a)]
    elif program not in BROWSERS and program not in SHARED_PROGRAMS:
        remembered = [a for a in accounts if program in a.programs]
        if remembered:
            return Found(Kind.SURE if len(remembered) == 1 else Kind.ASK, remembered)
    return Found(Kind.ASK if by_title else Kind.NONE, by_title)


def can_remember(program, url):
    return program not in BROWSERS and program not in SHARED_PROGRAMS and not is_web(url)
