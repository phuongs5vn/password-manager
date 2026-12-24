"""Tìm mật khẩu trùng và mật khẩu yếu. Mọi thứ tính ngay trong bộ nhớ, không gửi đi đâu."""
import re
from collections import defaultdict

from app import matching

MAX_LENGTH = 72  # zxcvbn báo lỗi với mật khẩu dài hơn
WEAK_SCORE = 2   # thang điểm từ 0 đến 4, từ mức này trở xuống là yếu
SCORE_LABELS = ("Đoán ra gần như ngay lập tức", "Rất dễ đoán", "Hơi dễ đoán")


class Checker:
    """Nhớ điểm đã chấm để không chấm lại mỗi lần mở trang. Khóa app thì gọi forget()."""

    def __init__(self):
        self._scores = {}

    def forget(self):
        self._scores.clear()

    def score(self, account):
        """0 đến 4, None nếu tài khoản không có mật khẩu."""
        if not account.password:
            return None
        key = account.password, account.title, account.username
        if key not in self._scores:
            from zxcvbn import zxcvbn  # chỉ nạp khi cần, để app mở nhanh hơn
            self._scores[key] = zxcvbn(account.password[:MAX_LENGTH], user_inputs=_known_words(account))["score"]
        return self._scores[key]

    def weak(self, accounts):
        """Các cặp (tài khoản, điểm), yếu nhất đứng trước."""
        scored = [(a, self.score(a)) for a in accounts if not a.is_deleted]
        return sorted(((a, score) for a, score in scored if score is not None and score <= WEAK_SCORE),
                      key=lambda pair: (pair[1], pair[0].title.casefold()))


def _known_words(account):
    """Tên và username, cả nguyên cụm lẫn từng từ, vì người ta hay ghép chúng vào mật khẩu."""
    known = [account.title, account.username, account.username.partition("@")[0]]
    for text in (account.title, account.username):
        plain = matching.plain_text(text)
        known += ["".join(plain.split()), *re.split(r"[\W_]+", plain)]
    return [word for word in dict.fromkeys(known) if len(word) > 2]


def shared(accounts):
    """Các nhóm từ hai tài khoản trở lên dùng chung một mật khẩu, nhóm đông đứng trước."""
    groups = defaultdict(list)
    for account in accounts:
        if account.password and not account.is_deleted:
            groups[account.password].append(account)
    found = [sorted(group, key=lambda a: a.title.casefold()) for group in groups.values() if len(group) > 1]
    return sorted(found, key=lambda group: (-len(group), group[0].title.casefold()))
