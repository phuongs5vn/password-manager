"""Mỗi tuần một việc: chọn việc giảm rủi ro nhiều nhất. Toàn hàm thuần."""
from collections import namedtuple
from datetime import date, timedelta

from app import health, links

# Điểm của từng vấn đề. Bằng điểm và cùng tên thì vấn đề đứng trước được chọn trước.
WEIGHTS = {
    "no_2fa": 4,           # không có 2FA mà có tài khoản khác phụ thuộc
    "shared": 3,           # mật khẩu trùng
    "weak": 3,             # mật khẩu yếu
    "no_recovery": 2,      # không có đường khôi phục
    "sim_only": 1,         # 2FA chỉ qua SIM
    "no_backup_codes": 1,  # có 2FA mà chưa cất mã dự phòng
}
SNOOZE_WEEKS = 4

Task = namedtuple("Task", "account_id problem score", defaults=(0,))


class Situation:
    """Ảnh chụp kho tại một lúc, đủ để biết tài khoản nào có vấn đề gì."""

    def __init__(self, accounts, anchors, checker):
        self.accounts = {a.id: a for a in accounts if not a.is_deleted}
        self.anchors = {a.id for a in anchors}
        self._sims = {a.id for a in anchors if a.kind == "sim"}
        self._checker = checker
        self._links = {aid: links.of(a) for aid, a in self.accounts.items()}
        self.dependents = links.dependents(self._links)
        self.twins = {a.id: len(group) - 1 for group in health.shared(self.accounts.values()) for a in group}

    def has(self, problem, account_id):
        account = self.accounts.get(account_id)
        if account is None:
            return False
        factors = set(account.second_factors)
        if problem == "no_2fa":
            return account.has_password and not factors and self.dependents[account_id] > 0
        if problem == "shared":
            return account_id in self.twins
        if problem == "weak":
            score = self._checker.score(account)
            return score is not None and score <= health.WEAK_SCORE
        if problem == "no_recovery":
            return account.has_password and not account.recovery
        if problem == "sim_only":
            return bool(factors) and factors <= self._sims
        if problem == "no_backup_codes":
            return bool(factors) and not account.has_backup_codes
        return False

    def tasks(self):
        """Mọi việc nên làm, việc giảm rủi ro nhiều nhất đứng đầu."""
        impact = links.impact(self._links, self.anchors)
        found = [Task(aid, problem, weight * (1 + impact[aid]))
                 for aid in self.accounts for problem, weight in WEIGHTS.items() if self.has(problem, aid)]
        return sorted(found, key=lambda task: (-task.score, self.accounts[task.account_id].title.casefold()))

    def title(self, task):
        name = self.accounts[task.account_id].title
        return {
            "no_2fa": f"Bật 2FA cho {name}",
            "shared": f"Đổi mật khẩu của {name}",
            "weak": f"Đổi mật khẩu của {name}",
            "no_recovery": f"Thêm đường khôi phục cho {name}",
            "sim_only": f"Thêm cách nhận mã 2FA ngoài SIM cho {name}",
            "no_backup_codes": f"Cất mã dự phòng 2FA của {name}",
        }[task.problem]

    def reason(self, task):
        name = self.accounts[task.account_id].title
        problem = {
            "no_2fa": f"{name} chưa có 2FA",
            "shared": f"{name} dùng chung mật khẩu với {self.twins.get(task.account_id)} nơi",
            "weak": f"Mật khẩu của {name} dễ đoán",
            "no_recovery": f"{name} chưa khai đường khôi phục nào",
            "sim_only": f"{name} chỉ nhận mã 2FA qua SIM, mất SIM là không vào được",
            "no_backup_codes": f"{name} có 2FA mà chưa cất mã dự phòng",
        }[task.problem]
        count = self.dependents[task.account_id]
        return problem + (f", và {count} tài khoản khác dựa vào nó." if count else ".")


# ------------------------------------------------------------------ việc của tuần

def monday(day=None):
    """Ngày thứ Hai của tuần ISO, dùng làm tên tuần."""
    day = day or date.today()
    return (day - timedelta(days=day.weekday())).isoformat()


def current(state, situation, week):
    """(trạng thái mới, việc của tuần này). Trong cùng một tuần thì việc không đổi.

    state là dict lưu trong kho. Việc là None khi không có gì để làm, đã làm xong hoặc đã để sau.
    """
    if state.get("week") == week:
        if state["closed"]:
            return state, None
        if state["task"] and state["task"][0] in situation.accounts:
            return state, Task(*state["task"])
    snoozed = {key: since for key, since in state.get("snoozed", {}).items() if _resting(since, week)}
    task = next((t for t in situation.tasks() if _key(t) not in snoozed), None)
    return {"week": week, "task": [task.account_id, task.problem] if task else None, "closed": False,
            "snoozed": snoozed}, task and Task(task.account_id, task.problem)


def close(state):
    """Xong việc tuần này."""
    return {**state, "closed": True}


def snooze(state):
    """Để sau: bốn tuần tới không nhắc lại việc này."""
    return {**state, "closed": True, "snoozed": {**state["snoozed"], _key(Task(*state["task"])): state["week"]}}


def _key(task):
    return f"{task.account_id}|{task.problem}"


def _resting(since, week):
    return date.fromisoformat(week) - date.fromisoformat(since) <= timedelta(weeks=SNOOZE_WEEKS)
