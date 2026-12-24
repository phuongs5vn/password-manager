"""Kho mẫu: mở được, chỉ có dữ liệu giả, và không bao giờ đụng vào kho thật."""
import os
import re
from pathlib import Path

import pytest

from app import health, links, paths
from app.vault import Vault, VaultError
from tools import demo_vault


def test_demo_vault_opens_and_shows_every_feature(tmp_path):
    path = demo_vault.create(tmp_path / "mau").path
    vault = Vault(path)
    vault.unlock(demo_vault.PASSWORD)
    accounts = vault.accounts()
    assert vault.damaged == 0 and len(accounts) == 10 and health.shared(accounts)
    known = {a.id: links.of(a) for a in accounts}
    lost = links.analyse(known, {a.id for a in vault.anchors()}, {"sim"})
    assert lost["gmail"] == "locked_out" and "safe" in lost.values()
    [photo] = [e.image for e in vault.journal("steam") if e.image]
    assert vault.image(photo).startswith(b"\xff\xd8\xff")


def test_demo_emails_are_not_real():
    text = Path(demo_vault.__file__).read_text(encoding="utf-8")
    assert set(re.findall(r"[\w.]+@([\w.]+)", text)) == {"example.com"}


def test_demo_vault_never_touches_the_real_one(tmp_path):
    with pytest.raises(VaultError, match="kho thật"):
        demo_vault.create(os.environ["LOCALAPPDATA"])
    assert not paths.vault_path().exists()
    demo_vault.create(tmp_path / "mau")
    with pytest.raises(VaultError, match="không ghi đè"):
        demo_vault.create(tmp_path / "mau")
