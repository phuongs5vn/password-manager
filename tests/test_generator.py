import random

import pytest

from app import generator
from app.ui.generator_dialog import PasswordGeneratorDialog


@pytest.mark.parametrize("length", [8, 20, 128])
def test_every_chosen_group_is_present(length):
    for _ in range(50):
        password = generator.generate(length)
        assert len(password) == length
        assert all(set(password) & set(chars) for chars in generator.GROUPS.values())


def test_only_chosen_groups_are_used():
    for _ in range(50):
        assert set(generator.generate(30, ["digits"])) <= set("0123456789")


@pytest.mark.parametrize("length, groups", [(7, ["lower"]), (129, ["lower"]), (20, [])])
def test_bad_input_is_refused(length, groups):
    with pytest.raises(ValueError):
        generator.generate(length, groups)


def test_does_not_depend_on_random_module():
    random.seed(1)
    first = generator.generate()
    random.seed(1)
    assert generator.generate() != first


def test_dialog_has_a_password_from_the_start(qtbot):
    dialog = PasswordGeneratorDialog(lambda text: None)
    qtbot.addWidget(dialog)
    assert len(dialog.result_display.text()) == 20
    for box in dialog.group_boxes.values():
        box.setChecked(False)
    assert not dialog.btn_use.isEnabled()
