import unicodedata

import pytest

from app import crypto

KEY = b"k" * 32
FAST = {"memory_kib": 19 * 1024, "iterations": 1, "lanes": 1}


def test_seal_roundtrip_and_fresh_nonce():
    first, second = (crypto.seal(KEY, "mẫu".encode(), b"aad") for _ in range(2))
    assert first != second
    assert crypto.open_sealed(KEY, first, b"aad").decode() == "mẫu"


@pytest.mark.parametrize("key, blob_change, aad", [(b"x" * 32, 0, b"aad"), (KEY, 1, b"aad"), (KEY, 0, b"khac")])
def test_wrong_key_changed_data_or_other_aad_fails(key, blob_change, aad):
    blob = bytearray(crypto.seal(KEY, b"data", b"aad"))
    blob[-1] ^= blob_change
    with pytest.raises(crypto.InvalidTag):
        crypto.open_sealed(key, bytes(blob), aad)


def test_short_blob_fails_cleanly():
    with pytest.raises(crypto.InvalidTag):
        crypto.open_sealed(KEY, b"", b"")


def test_same_accented_text_from_different_keyboards_gives_the_same_key():
    text = "mật khẩu tiếng Việt"
    keys = {crypto.derive_key(unicodedata.normalize(form, text), b"s" * 16, FAST) for form in ("NFC", "NFD")}
    assert len(keys) == 1


@pytest.mark.parametrize("name, value", [
    ("memory_kib", 19 * 1024 - 1), ("memory_kib", 1024 * 1024 + 1), ("iterations", 0), ("iterations", 21),
    ("lanes", 0), ("lanes", 17), ("iterations", "3"), ("iterations", True), ("lanes", None)])
def test_absurd_kdf_parameters_are_refused(name, value):
    with pytest.raises(ValueError):
        crypto.derive_key("x", b"s" * 16, {**FAST, name: value})


def test_default_parameters_match_the_design():
    from tests.conftest import REAL_KDF
    assert REAL_KDF == {"memory_kib": 65536, "iterations": 3, "lanes": 4}
    assert crypto.check_kdf(REAL_KDF) == REAL_KDF
