import os

import pytest

from app.autofill import Autofill
from app.typist import Fill, Outcome, Target, Typist
from app.windows import Window

USER, SECRET = "an@example.com", "Mật khẩu ẩn 1!"


@pytest.fixture
def state():
    return {"open": True}


@pytest.fixture
def typist(desktop, state):
    return Typist(is_unlocked=lambda: state["open"], **desktop.options())


def fill(typist, desktop, user=USER, secret=SECRET, human=False, target=None):
    """UI Automation tắt: gõ thẳng theo kịch bản như bản 1.1."""
    return typist.run(Fill(user, secret), Target(target or desktop.window, "phanmem.exe"), human)


def typed(desktop):
    return "".join(desktop.keys)


@pytest.mark.parametrize("human", [False, True])
def test_types_everything_including_accents_and_no_enter(typist, desktop, human):
    assert fill(typist, desktop, human=human) is Outcome.DONE
    assert desktop.keys == [*USER, "<tab>", *SECRET]


def test_switching_window_mid_password_stops_for_good(typist, desktop):
    target = desktop.window

    def interrupt(count):
        if count == len(USER) + 1 + 3:
            desktop.window = Window(200, "Zalo", 5)

    desktop.on_key = interrupt
    assert fill(typist, desktop, target=target) is Outcome.WINDOW_CHANGED
    assert typed(desktop) == USER + "<tab>" + SECRET[:3]
    desktop.window = target  # người dùng quay lại thì cũng không gõ tiếp
    assert typed(desktop) == USER + "<tab>" + SECRET[:3]


def test_switching_window_mid_username_stops(typist, desktop):
    target = desktop.window
    desktop.on_key = lambda count: setattr(desktop, "window", None) if count == 2 else None
    assert fill(typist, desktop, target=target) is Outcome.WINDOW_CHANGED
    assert typed(desktop) == USER[:2]


@pytest.mark.parametrize("after", [0, 1, 4])
def test_switching_tab_before_or_during_password_stops(typist, desktop, after):
    """after = số ký tự mật khẩu đã gõ khi đổi tab. Cửa sổ vẫn là một, chỉ tiêu đề đổi."""
    target = desktop.window

    def interrupt(count):
        if count == len(USER) + 1 + after:
            desktop.window = Window(target.handle, "Tab khác", target.pid)

    desktop.on_key = interrupt
    assert fill(typist, desktop, target=target) is Outcome.TITLE_CHANGED
    assert typed(desktop) == USER + "<tab>" + SECRET[:after]


@pytest.mark.parametrize("after", [1, len(USER) + 1, len(USER) + 5])
def test_locking_while_typing_stops(typist, desktop, state, after):
    desktop.on_key = lambda count: state.update(open=False) if count == after else None
    assert fill(typist, desktop) is Outcome.LOCKED
    assert len(desktop.keys) == after


def test_waits_for_modifier_keys(typist, desktop):
    desktop.held = 5
    assert fill(typist, desktop, "a", "b") is Outcome.DONE
    assert desktop.keys == ["a", "<tab>", "b"]


def test_gives_up_when_modifiers_stay_down(typist, desktop):
    desktop.held = 10_000
    assert fill(typist, desktop, "a", "b") is Outcome.MODIFIERS_HELD
    assert desktop.keys == []


def test_modifier_pressed_before_tab_does_not_switch_tabs(typist, desktop):
    desktop.on_key = lambda count: setattr(desktop, "held", 10_000) if count == 1 else None
    assert fill(typist, desktop, "a", "b") is Outcome.MODIFIERS_HELD
    assert desktop.keys == ["a"]


@pytest.mark.parametrize("bad", ["a\nb", "a\tb", "\x1b"])
def test_control_characters_are_never_typed(typist, desktop, bad):
    assert fill(typist, desktop, "a", bad) is Outcome.UNTYPABLE
    assert desktop.keys == []


def test_windows_error_does_not_leak(typist, desktop):
    def broken(count):
        raise OSError(SECRET)

    desktop.on_key = broken
    outcome = fill(typist, desktop)
    assert outcome is Outcome.ERROR and SECRET not in outcome.value


# ------------------------------------------------------- đếm ngược và luồng gõ

@pytest.fixture
def filler(qtbot, desktop, state):
    return Autofill(lambda: state["open"], second_ms=5, program=desktop.program, **desktop.options())


def run(qtbot, filler, delay=1, job=Fill(USER, SECRET)):
    filler.ready.connect(lambda target: filler.type(job))
    with qtbot.waitSignal(filler.finished, timeout=3000) as signal:
        assert filler.start(delay)
    return signal.args[0]


def nobody_may_choose(filler):
    filler.ready.connect(lambda target: pytest.fail("không được hỏi tới tài khoản"))


@pytest.mark.parametrize("delay", [0, 1, 2, 3])
def test_countdown_then_type(qtbot, filler, desktop, delay):
    seen = []
    filler.changed.connect(lambda: seen.append(filler.remaining) if filler.counting else None)
    assert run(qtbot, filler, delay) is Outcome.DONE
    assert seen == list(range(delay, 0, -1))
    assert desktop.keys == [*USER, "<tab>", *SECRET]


def test_target_is_the_window_at_the_end_of_the_countdown(qtbot, filler, desktop):
    targets = []
    filler.ready.connect(targets.append)
    filler.start(2)
    desktop.window = Window(300, "Trang khác", 7)
    qtbot.waitUntil(lambda: bool(targets))
    assert targets == [Target(desktop.window, "phanmem.exe")] and filler.choosing
    filler.cancel()
    assert not filler.active and desktop.keys == []


@pytest.mark.parametrize("wait", [False, True])
def test_cancel_before_typing(qtbot, filler, desktop, wait):
    nobody_may_choose(filler)
    with qtbot.waitSignal(filler.finished) as signal:
        filler.start(1 if wait else 0)
        filler.cancel()
    assert signal.args[0] is Outcome.CANCELLED
    qtbot.wait(50)
    assert desktop.keys == [] and not filler.active


def test_cancelled_look_does_not_leak_into_the_next_one(qtbot, filler, desktop):
    targets = []
    filler.ready.connect(targets.append)
    filler.start()
    filler.cancel()
    desktop.window = Window(300, "Cửa sổ sau", 7)
    filler.start()
    qtbot.waitUntil(lambda: bool(targets))
    qtbot.wait(30)
    assert [target.window.handle for target in targets] == [300]
    filler.cancel()


def test_locking_during_countdown_never_reads_password(qtbot, filler, desktop, state):
    nobody_may_choose(filler)
    with qtbot.waitSignal(filler.finished) as signal:
        filler.start(2)
        state["open"] = False
    assert signal.args[0] is Outcome.LOCKED
    assert desktop.keys == []


def test_does_not_type_into_itself(qtbot, filler, desktop):
    desktop.window = Window(1, "", os.getpid())
    assert run(qtbot, filler) is Outcome.OWN_WINDOW
    assert desktop.keys == []


def test_no_window(qtbot, filler, desktop):
    desktop.window = None
    assert run(qtbot, filler) is Outcome.NO_WINDOW


def test_cancel_while_typing_stops_at_once(qtbot, filler, desktop):
    """Sau khi cancel() trả về thì không còn phím nào được gõ."""
    import time
    desktop.on_sleep = lambda: time.sleep(0.005)
    filler.ready.connect(lambda target: filler.type(Fill("a" * 500, SECRET)))
    with qtbot.waitSignal(filler.finished, timeout=3000) as signal:
        filler.start(1)
        qtbot.waitUntil(lambda: len(desktop.keys) > 3)
        filler.cancel()
        count = len(desktop.keys)
    assert signal.args[0] is Outcome.CANCELLED
    assert len(desktop.keys) == count < 500


def test_second_start_is_ignored_while_active(qtbot, filler, desktop):
    filler.ready.connect(lambda target: filler.type(Fill("a", "b")))
    assert filler.start(1)
    assert not filler.start(1)
    qtbot.waitUntil(lambda: not filler.active)
    assert desktop.keys == ["a", "<tab>", "b"]
