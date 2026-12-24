import pytest

from app import sequence


def names(text):
    return [name for name, _ in sequence.parse(text)]


def test_presets_and_default():
    assert names("") == names(sequence.ONE_PAGE) == ["USERNAME", "TAB", "PASSWORD"]
    assert names(sequence.TWO_PAGES) == ["USERNAME", "ENTER", "WAIT_PASSWORD", "PASSWORD"]
    assert names(sequence.ONLY_PASSWORD) == ["PASSWORD"]


def test_wait_and_spaces():
    assert sequence.parse(" {username} {wait 0.5}{Wait 10} {PASSWORD}") == (
        ("USERNAME", 0), ("WAIT", 0.5), ("WAIT", 10.0), ("PASSWORD", 0))


@pytest.mark.parametrize("text", ["{USERNAME}abc{PASSWORD}", "{USERNAME", "abc", "{F4}{PASSWORD}", "{TAB}{ENTER}",
                                  "{WAIT}{PASSWORD}", "{WAIT 0.4}{PASSWORD}", "{WAIT 11}{PASSWORD}", "{WAIT x}{PASSWORD}",
                                  "{WAIT -1}{PASSWORD}", "{WAIT nan}{PASSWORD}", "{PASSWORD 2}", "{{PASSWORD}}", "{}"])
def test_anything_else_is_refused(text):
    with pytest.raises(ValueError):
        sequence.parse(text)
