"""Trang Bản đồ: nếu mất SIM hay Gmail thì mất theo những gì."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from app import links
from app.links import Links
from app.ui import dialogs
from app.ui.graph import STATE_LABELS, Graph
from app.ui.links_form import AnchorsDialog, join_names, link_names
from app.ui.widgets import Dropdown, button, card, clear_layout, flow, label, page_header, scroll

NOTE = "Kết quả chỉ đúng theo thông tin bạn đã khai."
HINT = "Bấm vào một thứ ở trên hoặc trên sơ đồ để xem nếu mất nó thì mất theo những gì."
START = ("Chưa có gì để vẽ. Bấm Điểm tựa để thêm SIM hoặc thiết bị, rồi mở từng tài khoản và khai phần "
         "Đường vào: đăng nhập bằng gì, nhận mã 2FA ở đâu, khôi phục qua đâu.")


class MapPage(QWidget):
    def __init__(self, session, edit_links):
        """edit_links(id) mở phần Đường vào của tài khoản, trả về True nếu có lưu."""
        super().__init__()
        self.vault = session.vault
        self.edit_links = edit_links
        self.lost = set()
        self.accounts, self.anchors, self.names = {}, set(), {}

        self.btn_anchors = button("Điểm tựa", self.edit_anchors)
        self.btn_reset = button("Bỏ chọn hết", self.reset)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addLayout(page_header("Bản đồ tài khoản", "Nếu tôi mất…"))
        top.addStretch()
        top.addWidget(self.btn_reset, 0, Qt.AlignBottom)
        top.addWidget(self.btn_anchors, 0, Qt.AlignBottom)

        self.chips = flow()
        self.others = Dropdown()
        self.btn_other = button("Chọn", self._choose_other, "chip")
        self.others.setMinimumWidth(220)
        self.chip_area = scroll(self.chips)
        pick = QHBoxLayout()
        pick.setSpacing(10)
        pick.addWidget(self.chip_area, 1, Qt.AlignTop)
        pick.addWidget(self.others, 0, Qt.AlignTop)
        pick.addWidget(self.btn_other, 0, Qt.AlignTop)

        self.graph = Graph()
        self.graph.toggled.connect(self.toggle)
        self.legend = label("Nét liền: để đăng nhập hoặc nhận mã 2FA. Nét đứt: để khôi phục.", "muted", wrap=True)
        self.results = QWidget()
        self.results_layout = QVBoxLayout(self.results)
        self.results_layout.setContentsMargins(0, 0, 10, 0)
        self.results_layout.setSpacing(8)
        self.note = label(NOTE, "muted", wrap=True)
        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(card(self.graph, self.legend, margins=(10, 10, 10, 10)), 11)
        body.addWidget(card(scroll(self.results), self.note), 10)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addLayout(top)
        layout.addLayout(pick)
        layout.addLayout(body, 1)

    # ------------------------------------------------------------- dữ liệu

    def load(self):
        """Đọc lại kho. Gọi mỗi lần mở trang và sau khi sửa."""
        accounts = self.vault.accounts()
        self.accounts = {a.id: links.of(a) for a in accounts}
        self.anchors = {a.id for a in self.vault.anchors()}
        self.names = link_names(self.vault)
        self.lost &= self.anchors | set(self.accounts)
        used = links.dependents(self.accounts)
        middle = [a.id for a in accounts if used[a.id]]
        self.columns = ([a.id for a in self.vault.anchors()], middle, [a.id for a in accounts if not used[a.id]])
        self.show_state()

    def show_state(self):
        self._show_choices()
        states = links.analyse(self.accounts, self.anchors, self.lost)
        shown = {**states, **dict.fromkeys(self.lost, "lost")} if self.lost else \
            {aid: state for aid, state in states.items() if state == "unknown"}
        edges = [(way, aid, way in a.recovery and way not in a.sign_in_with | a.second_factors)
                 for aid, a in self.accounts.items() for way in sorted(a.ways)]
        self.graph.show_map(self.columns, self.names, edges, shown)
        self._show_results(states)

    def _show_choices(self):
        choices = [*self.columns[0], *self.columns[1]]
        choices += sorted(self.lost - set(choices), key=self.names.get)
        clear_layout(self.chips.layout())
        for item_id in choices:
            chip = button(self.names[item_id], lambda i=item_id: self.toggle(i), "chip", checkable=True)
            chip.setChecked(item_id in self.lost)
            self.chips.layout().addWidget(chip)
        self.others.clear()
        for item_id in self.columns[2]:
            if item_id not in self.lost:
                self.others.addItem(self.names[item_id], item_id)
        for widget in (self.others, self.btn_other):
            widget.setVisible(self.others.count() > 0)
        self.btn_reset.setVisible(bool(self.lost))
        self._fit_chips()

    def _fit_chips(self):
        """Vừa đủ cho các nút, tối đa hai hàng rồi mới cuộn."""
        needed = self.chips.layout().heightForWidth(self.chip_area.viewport().width())
        self.chip_area.setFixedHeight(max(42, min(needed + 2, 76)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_chips()

    # ------------------------------------------------------------- kết quả

    def _show_results(self, states):
        clear_layout(self.results_layout)
        undeclared = sum(a == Links() for a in self.accounts.values())
        self.note.setText(NOTE + (f" {undeclared} tài khoản chưa khai Đường vào, app coi như chỉ cần mật khẩu "
                                  "là vào được." if undeclared else ""))
        if not self.lost:
            empty = not self.anchors and all(not a.ways for a in self.accounts.values())
            self.results_layout.addWidget(label(START if empty else HINT, "soft", wrap=True))
        kept = links.solve(self.accounts, self.anchors, self.lost)[0]
        for state in links.ORDER:
            found = [aid for aid in self._sorted(states) if states[aid] == state]
            if not found or (not self.lost and state != "unknown"):
                continue
            self.results_layout.addWidget(label(f"{STATE_LABELS[state]} ({len(found)})", "heading"))
            if state == "safe":
                self.results_layout.addWidget(label(", ".join(self.names[aid] for aid in found), "soft", wrap=True))
                continue
            for aid in found:
                self.results_layout.addWidget(self._result(aid, state, kept))
        self.results_layout.addStretch()

    def _sorted(self, ids):
        return sorted(ids, key=lambda aid: self.names[aid].casefold())

    def _result(self, aid, state, kept):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 2, 0, 6)
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(label(self.names[aid], wrap=True))
        text.addWidget(label(self.explain(aid, state, kept), "muted", wrap=True))
        layout.addLayout(text, 1)
        edit = button("Đường vào", lambda: self.edit(aid), "chip")
        edit.setAccessibleName(f"Mở phần Đường vào của {self.names[aid]}")
        layout.addWidget(edit, 0, Qt.AlignTop)
        return row

    def explain(self, aid, state, kept):
        a, name = self.accounts[aid], self.names[aid]
        gone = join_names(self.names.get(way, "mục đã xóa") for way in sorted(a.ways - kept))
        reason = {
            "locked_out": "Không còn đường nào để vào.",
            "needs_recovery": f"Không đăng nhập được, phải khôi phục qua "
                              f"{join_names(self.names[way] for way in sorted(a.recovery & kept))}.",
            "weakened": f"Vẫn vào được nhưng mất {gone}.",
            "unknown": "Theo thông tin đã khai thì chưa có đường nào để vào.",
        }[state]
        advice = {
            "backup_codes": f"Nên lưu mã dự phòng cho {name}.",
            "password": f"Nên đặt mật khẩu riêng cho {name}.",
            "recovery": f"Nên thêm một đường khôi phục khác cho {name}.",
            "second_factor": f"Nên thêm một nơi nhận mã 2FA khác cho {name}.",
            "declare": f"Hãy khai thêm Đường vào cho {name}.",
            "": "",
        }[links.advice(aid, self.accounts, self.anchors, self.lost)]
        return f"{reason} {advice}".strip()

    # ------------------------------------------------------------- thao tác

    def toggle(self, item_id):
        self.lost ^= {item_id}
        self.show_state()

    def reset(self):
        self.lost = set()
        self.show_state()

    def _choose_other(self):
        if self.others.currentData():
            self.toggle(self.others.currentData())

    def edit(self, account_id):
        if self.edit_links(account_id) and self.vault.is_open:
            self.load()

    def edit_anchors(self):
        dialogs.run(AnchorsDialog(self.vault, self))
        if self.vault.is_open:
            self.load()

    def wipe(self):
        """Bỏ mọi tên đang hiện, gọi khi khóa app."""
        self.graph.clear()
        clear_layout(self.chips.layout())
        clear_layout(self.results_layout)
        self.others.clear()
