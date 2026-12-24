"""Bản đồ tài khoản: mất một thứ thì mất theo những gì. Toàn hàm thuần."""
from collections import Counter
from dataclasses import dataclass, field, replace

ORDER = ("locked_out", "needs_recovery", "weakened", "unknown", "safe")
BROKEN = ("locked_out", "needs_recovery")


@dataclass
class Links:
    has_password: bool = True
    sign_in_with: set[str] = field(default_factory=set)      # id tài khoản, ví dụ Google
    second_factors: set[str] = field(default_factory=set)    # id SIM, thiết bị hoặc email; chỉ cần một
    has_backup_codes: bool = False
    recovery: set[str] = field(default_factory=set)          # id email hoặc SIM; chỉ cần một

    @property
    def ways(self):
        return self.sign_in_with | self.second_factors | self.recovery


def of(account):
    return Links(account.has_password, set(account.sign_in_with), set(account.second_factors),
                 account.has_backup_codes, set(account.recovery))


def solve(accounts, anchors, lost):
    """(những thứ còn giữ được, những tài khoản còn đăng nhập được).

    Bắt đầu từ các điểm tựa còn lại rồi lan dần, nên hai tài khoản chỉ khôi phục được qua nhau
    không bị tính nhầm là an toàn.
    """
    ok = anchors - lost
    login = set()
    changed = True
    while changed:
        changed = False
        for aid, a in accounts.items():
            if aid in lost:
                continue
            second = not a.second_factors or a.has_backup_codes or a.second_factors & ok
            can_login = bool((a.has_password and second) or a.sign_in_with & ok)
            if can_login and aid not in login:
                login.add(aid)
                changed = True
            if (can_login or a.recovery & ok) and aid not in ok:
                ok.add(aid)
                changed = True
    return ok, login


def analyse(accounts: dict[str, Links], anchors: set[str], lost: set[str]) -> dict[str, str]:
    return _compare(accounts, lost, solve(accounts, anchors, set()), solve(accounts, anchors, lost))


def _compare(accounts, lost, before, after):
    (ok0, login0), (ok1, login1) = before, after
    result = {}
    for aid, a in accounts.items():
        if aid in lost:
            result[aid] = "lost"
        elif aid not in ok0:
            result[aid] = "unknown"      # dữ liệu khai chưa đủ, không kết luận
        elif aid not in ok1:
            result[aid] = "locked_out"
        elif aid in login0 and aid not in login1:
            result[aid] = "needs_recovery"
        elif a.ways & (ok0 - ok1):
            result[aid] = "weakened"
        else:
            result[aid] = "safe"
    return result


def impact(accounts, anchors):
    """Mỗi tài khoản nếu mất thì kéo theo bao nhiêu tài khoản khác phải khôi phục hoặc mất hẳn."""
    before = solve(accounts, anchors, set())
    used = set().union(*(a.ways for a in accounts.values())) if accounts else set()
    counts = {}
    for aid in accounts:
        states = _compare(accounts, {aid}, before, solve(accounts, anchors, {aid})) if aid in used else {}
        counts[aid] = sum(state in BROKEN for state in states.values())
    return counts


def dependents(accounts):
    """Mỗi điểm tựa hay tài khoản đang được bao nhiêu tài khoản khác trỏ tới."""
    return Counter(way for aid, a in accounts.items() for way in a.ways - {aid})


def advice(aid, accounts, anchors, lost):
    """Việc nên làm trước cho một tài khoản, "" nếu không cần. Chỉ nêu việc đã thử và thấy có tác dụng."""
    states = analyse(accounts, anchors, lost)
    a, state = accounts[aid], states[aid]
    if state == "unknown":
        return "declare"
    if state in BROKEN:
        fixes = [("backup_codes", replace(a, has_backup_codes=True))] if a.second_factors else []
        if not a.has_password:
            fixes.append(("password", replace(a, has_password=True)))
        for name, fixed in fixes:
            if analyse({**accounts, aid: fixed}, anchors, lost)[aid] not in BROKEN:
                return name
        return "recovery"
    if state == "weakened":
        kept = solve(accounts, anchors, lost)[0]
        if a.recovery and not a.recovery & kept:
            return "recovery"
        if a.second_factors and not a.second_factors & kept:
            return "second_factor"
    return ""
