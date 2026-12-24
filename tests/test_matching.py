import pytest

from app import matching
from app.matching import Kind
from app.uia import Field
from app.vault import Account

FACEBOOK = Account(id="fb", title="Facebook", url="https://www.facebook.com")
FACEBOOK_2 = Account(id="fb2", title="Facebook phụ", url="facebook.com")
BANK = Account(id="nh", title="Ngân hàng mẫu", url="https://nganhangmau.com.vn")
NO_URL = Account(id="kd", title="Diễn đàn cây cảnh")
ALL = [FACEBOOK, BANK, NO_URL]


@pytest.mark.parametrize("page, matches", [
    ("https://facebook.com/login", True),
    ("https://m.facebook.com", True),
    ("http://facebook.com", False),
    ("https://facebook.com.dangnhap.example", False),
    ("https://notfacebook.com", False),
])
def test_domain_table_from_the_guide(page, matches):
    assert matching.url_matches("https://www.facebook.com", page) is matches


@pytest.mark.parametrize("saved, page, matches", [
    ("facebook.com", "https://facebook.com", True),           # không ghi giao thức thì hiểu là https
    ("facebook.com/login", "http://facebook.com", False),
    ("http://router.example", "http://router.example/", True),
    ("http://router.example", "https://router.example/", True),
    ("https://accounts.google.com", "https://google.com", False),
    ("https://FACEBOOK.com.", "https://facebook.com:443/x", True),
    ("https://facebook.com", "https://facebook.com@xau.example", False),
    ("https://facebook.com", "https://xau.example/facebook.com", False),
    ("https://facebook.com", "https://fаcebook.com", False),  # chữ а thứ hai là chữ Kirin
    ("https://bücher.example", "https://xn--bcher-kva.example", True),
    ("", "https://facebook.com", False),
    ("https://facebook.com", "chrome://settings", False),
    ("https://[hỏng", "https://facebook.com", False),
])
def test_more_domains(saved, page, matches):
    assert matching.url_matches(saved, page) is matches


@pytest.mark.parametrize("title, matches", [
    ("Facebook - Đăng nhập hoặc đăng ký - Google Chrome", True),
    ("(1) FACEBOOK - Google Chrome", True),
    ("Notfacebook - Google Chrome", False),
    ("Đăng nhập - Google Chrome", False),
])
def test_title_whole_words(title, matches):
    assert bool(matching.title_score(FACEBOOK, title)) is matches


def test_title_ignores_accents_short_words_and_the_browser_name():
    assert matching.title_score(NO_URL, "DIEN DAN CAY CANH")
    assert not matching.title_score(Account(title="An"), "An - Google Chrome")
    assert not matching.title_score(Account(title="Google"), "Trang bất kỳ - Google Chrome")
    assert matching.title_score(Account(title="NH", url="https://nganhangmau.com.vn"), "nganhangmau")
    assert not matching.title_score(Account(title="NH", url="https://nganhangmau.com.vn"), "com")


def find(accounts=ALL, title="Trang lạ", program="chrome.exe", url=""):
    found = matching.find(accounts, title, program, url)
    return found.kind, [a.id for a in found.accounts]


def test_domain_with_one_account_is_sure():
    assert find(url="https://m.facebook.com") == (Kind.SURE, ["fb"])


def test_domain_with_many_accounts_asks():
    assert find([FACEBOOK, FACEBOOK_2, BANK], url="https://facebook.com") == (Kind.ASK, ["fb", "fb2"])


def test_extra_url_counts_as_the_account_domain():
    google = Account(id="g", title="YouTube", url="https://youtube.com", extra_urls=("https://accounts.google.com",))
    assert find([google], url="https://accounts.google.com/signin") == (Kind.SURE, ["g"])


def test_browser_title_alone_always_asks():
    assert find(title="Facebook - Google Chrome") == (Kind.ASK, ["fb"])


def test_fake_page_with_a_familiar_title_suggests_nothing():
    """Đọc được tên miền mà không khớp thì tiêu đề giống cũng không gợi ý tài khoản đã có địa chỉ."""
    assert find(title="Facebook", url="https://facebook.com.dangnhap.example") == (Kind.NONE, [])
    assert find(title="Diễn đàn cây cảnh", url="https://caycanh.example") == (Kind.ASK, ["kd"])


def test_program_and_account_pair_is_sure():
    game = Account(id="g", title="Trò chơi", programs=("game.exe",))
    assert find([game, FACEBOOK], title="Đăng nhập", program="game.exe") == (Kind.SURE, ["g"])
    assert find([game, FACEBOOK], title="Trò chơi", program="khac.exe") == (Kind.ASK, ["g"])
    assert find([Account(id="x", title="x", programs=("chrome.exe",))]) == (Kind.NONE, [])


def test_trash_is_ignored():
    trashed = Account(id="cu", title="Facebook", url="https://facebook.com", is_deleted=True, programs=("a.exe",))
    assert find([trashed], url="https://facebook.com", title="Facebook") == (Kind.NONE, [])
    assert find([trashed], program="a.exe", title="Facebook") == (Kind.NONE, [])


def test_better_title_match_comes_first():
    one, two = Account(id="1", title="Diễn đàn"), Account(id="2", title="Diễn đàn cây cảnh")
    assert find([one, two], title="Diễn đàn cây cảnh")[1] == ["2", "1"]


@pytest.mark.parametrize("field, program, browser_ui", [
    (Field("Edit", is_address_bar=True), "chrome.exe", True),
    (Field("Edit"), "firefox.exe", True),                                     # ô ngoài trang: thanh địa chỉ, ô tìm
    (Field("Button"), "msedge.exe", True),
    (Field("Edit", in_page=True, url="chrome://new-tab-page/"), "chrome.exe", True),
    (Field("Edit", in_page=True, url="https://ntp.msn.com/edge/ntp"), "msedge.exe", True),
    (Field("Edit", in_page=True, url="https://facebook.com"), "chrome.exe", False),
    (Field("Edit", in_page=True, url="file:///C:/trang.html"), "chrome.exe", False),
    (Field("Edit", in_page=True), "chrome.exe", False),                       # trong trang, chưa đọc được địa chỉ
    (Field("Pane"), "chrome.exe", False),                                     # chưa biết ô nào
    (Field("Edit"), "phanmem.exe", False),
    (None, "chrome.exe", False),
])
def test_browser_own_fields(field, program, browser_ui):
    assert matching.is_browser_ui(field, program) is browser_ui


def test_names_shown_to_the_user():
    assert matching.site_name("https://www.facebook.com/login?x=1") == "www.facebook.com"
    assert matching.site_name("facebook.com") == "facebook.com"
    assert "không mã hóa" in matching.site_name("http://facebook.com")
    assert matching.site_name("https://fаcebook.com").startswith("xn--")
    assert matching.origin("https://m.facebook.com/login?token=1#x") == "https://m.facebook.com"
    assert "facebook" not in repr(Field("Edit", in_page=True, url="https://facebook.com"))


def test_programs_worth_remembering():
    assert matching.can_remember("game.exe", "")
    for program, url in (("chrome.exe", ""), ("applicationframehost.exe", ""), ("", ""), ("game.exe", "https://a.example")):
        assert not matching.can_remember(program, url)
