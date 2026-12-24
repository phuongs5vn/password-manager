import time

import pytest

from app import backup, links
from app.links import Links, advice, analyse, impact
from app.vault import Account, Anchor, Vault
from tests.conftest import PASSWORD

SECRET = "mật khẩu sao lưu giả"
ANCHORS = {"sim", "phone"}
MAP = {
    "Gmail": Links(second_factors={"sim"}, recovery={"sim"}),
    "Facebook": Links(second_factors={"sim"}, recovery={"Gmail"}),
    "Shop": Links(has_password=False, sign_in_with={"Gmail"}),
    "Game": Links(recovery={"Gmail"}),
    "GitHub": Links(second_factors={"phone"}, has_backup_codes=True, recovery={"Gmail"}),
    "Mạng cũ": Links(second_factors={"phone"}, recovery={"Gmail"}),
}


@pytest.mark.parametrize("name, sim, gmail, phone", [
    ("Gmail", "locked_out", "lost", "safe"),
    ("Facebook", "locked_out", "weakened", "safe"),
    ("Shop", "locked_out", "locked_out", "safe"),
    ("Game", "weakened", "weakened", "safe"),
    ("GitHub", "weakened", "weakened", "weakened"),
    ("Mạng cũ", "weakened", "weakened", "needs_recovery"),
])
def test_table_from_the_guide(name, sim, gmail, phone):
    assert [analyse(MAP, ANCHORS, {lost})[name] for lost in ("sim", "Gmail", "phone")] == [sim, gmail, phone]


def test_two_accounts_recovering_each_other_are_not_safe():
    pair = {"a": Links(second_factors={"sim"}, recovery={"b"}), "b": Links(second_factors={"sim"}, recovery={"a"})}
    assert analyse(pair, ANCHORS, {"sim"}) == {"a": "locked_out", "b": "locked_out"}


def test_nothing_lost_and_missing_information():
    assert set(analyse(MAP, ANCHORS, set()).values()) == {"safe"}
    unknown = {"x": Links(has_password=False), "y": Links(has_password=False, sign_in_with={"không còn"})}
    assert analyse(unknown, ANCHORS, {"sim"}) == {"x": "unknown", "y": "unknown"}


def test_losing_many_things_at_once():
    states = analyse(MAP, ANCHORS, {"sim", "phone", "Gmail"})
    assert states == {"Gmail": "lost", "Facebook": "locked_out", "Shop": "locked_out", "Game": "weakened",
                      "GitHub": "weakened", "Mạng cũ": "locked_out"}


def test_impact_counts_broken_accounts_only():
    assert impact(MAP, ANCHORS) == {"Gmail": 1, "Facebook": 0, "Shop": 0, "Game": 0, "GitHub": 0, "Mạng cũ": 0}
    assert links.dependents(MAP) == {"Gmail": 5, "sim": 2, "phone": 2}


@pytest.mark.parametrize("lost, name, expected", [
    ("sim", "Gmail", "backup_codes"), ("Gmail", "Shop", "password"), ("Gmail", "Game", "recovery"),
    ("phone", "Mạng cũ", "backup_codes"), ("phone", "GitHub", "second_factor"), ("phone", "Gmail", ""),
])
def test_advice_is_about_something_that_helps(lost, name, expected):
    assert advice(name, MAP, ANCHORS, {lost}) == expected


def test_advice_when_nothing_simple_helps():
    accounts = {"x": Links(has_password=False, second_factors={"sim"}, recovery={"sim"})}
    assert advice("x", accounts, ANCHORS, {"sim"}) == "recovery"
    assert advice("y", {"y": Links(has_password=False)}, ANCHORS, set()) == "declare"


def test_large_vault_is_quick():
    accounts = {f"a{i}": Links(second_factors={"sim"}, recovery={f"a{i // 3}"} if i else set()) for i in range(400)}
    started = time.perf_counter()
    analyse(accounts, ANCHORS, {"sim"})
    assert time.perf_counter() - started < 0.5


# --------------------------------------------------------------------- trong kho

@pytest.fixture
def vault(tmp_path):
    vault = Vault.create(tmp_path / "vault.db", PASSWORD)
    vault.add_many([
        Account(id="gmail", title="Gmail", username="a", password="1", second_factors=("sim",), recovery=("sim",)),
        Account(id="shop", title="Shop", username="b", has_password=False, sign_in_with=("gmail",)),
        Account(id="game", title="Game", username="c", password="3", recovery=("gmail", "sim"), has_backup_codes=True),
    ], anchors=[Anchor("sim", "SIM mẫu", "sim"), Anchor("phone", "Điện thoại mẫu", "device")])
    return vault


def reopen(vault):
    again = Vault(vault.path)
    again.unlock(PASSWORD)
    return again


def ways(vault):
    """Đường vào của từng tài khoản, viết bằng tên thay cho id."""
    names = {a.id: a.title for a in vault.all_accounts()} | {a.id: a.name for a in vault.anchors()}
    return {a.title: sorted(names[way] for way in a.linked_ids) for a in vault.all_accounts()}


WAYS = {"Gmail": ["SIM mẫu"], "Shop": ["Gmail"], "Game": ["Gmail", "SIM mẫu"]}


def test_links_and_anchors_survive_reopening(vault):
    again = reopen(vault)
    assert again.anchors() == vault.anchors() == [Anchor("sim", "SIM mẫu", "sim"), Anchor("phone", "Điện thoại mẫu", "device")]
    assert ways(again) == WAYS and again.get("shop").has_password is False and again.get("game").has_backup_codes
    data = vault.path.read_bytes()
    assert "SIM mẫu".encode() not in data and "Điện thoại mẫu".encode() not in data


def test_deleting_removes_every_link_to_it(vault):
    assert [a.title for a in vault.linked_to(["gmail"])] == ["Shop", "Game"]
    vault.delete("gmail")
    assert ways(vault) == {"Shop": [], "Game": ["SIM mẫu"]} == ways(reopen(vault))
    vault.delete_anchor("sim")
    assert ways(reopen(vault)) == {"Shop": [], "Game": []}
    assert [a.name for a in reopen(vault).anchors()] == ["Điện thoại mẫu"]


def test_moving_to_the_trash_keeps_links(vault):
    vault.set_deleted("gmail", True)
    assert ways(reopen(vault)) == WAYS
    vault.empty_trash()
    assert ways(reopen(vault)) == {"Shop": [], "Game": ["SIM mẫu"]}


@pytest.fixture(params=["pmbackup", "json"])
def imported(vault, tmp_path, request):
    path = tmp_path / f"luu.{request.param}"
    if request.param == "json":
        backup.export_json(vault, path)
        return backup.read_file(path)
    backup.write_backup(vault, path, SECRET)
    return backup.read_file(path, SECRET)


def test_import_into_an_empty_vault_keeps_the_map(vault, imported, tmp_path):
    other = Vault.create(tmp_path / "khac.db", PASSWORD)
    backup.apply_import(other, imported, False)
    assert ways(reopen(other)) == WAYS and other.anchors() == vault.anchors()


def test_import_twice_keeping_both_links_the_new_copies_together(vault, imported):
    backup.apply_import(vault, imported, True)
    assert len(vault.anchors()) == 2  # điểm tựa giống hệt thì dùng chung
    new = {a.title: a for a in vault.all_accounts() if a.id not in ("gmail", "shop", "game")}
    assert new["Shop"].sign_in_with == (new["Gmail"].id,) and new["Game"].recovery == (new["Gmail"].id, "sim")
    assert vault.get("shop").sign_in_with == ("gmail",)


def test_skipped_duplicates_link_to_the_account_already_there(vault, imported, tmp_path):
    other = Vault.create(tmp_path / "khac.db", PASSWORD)
    mine = other.save(Account(title="Gmail", username="a", password="mật khẩu mới"))
    assert backup.apply_import(other, imported, False) == 2
    shop = next(a for a in other.accounts() if a.title == "Shop")
    assert shop.sign_in_with == (mine.id,)
    assert other.get(mine.id) == mine  # tài khoản đang có không bị sửa


def test_same_id_for_another_account_does_not_mix_links(vault, imported, tmp_path):
    other = Vault.create(tmp_path / "khac.db", PASSWORD)
    other.add_many([Account(id="gmail", title="Không liên quan", password="x")], anchors=[Anchor("sim", "SIM khác", "sim")])
    backup.apply_import(other, imported, False)
    assert ways(other) == {**WAYS, "Không liên quan": []}
