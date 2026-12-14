import pytest
from link_extractor import extract_links

GOOD = [
    ("vào bit.ly/abc123 nhé", "bit.ly/abc123"),
    ("nhận quà abc.xyz/nhan-qua", "abc.xyz/nhan-qua"),
    ("xem abc.xyz.", "abc.xyz"),
    ("(shopee-sale.top)", "shopee-sale.top"),
    ("vay tại vaynhanh.com.vn!", "vaynhanh.com.vn"),
    ("SHOP.COM giảm giá", "SHOP.COM"),
    ("nhắn t.me/kenhlua", "t.me/kenhlua"),
    ("link is.gd/x9", "is.gd/x9"),
    ("vào abc.com:8080/login", "abc.com:8080/login"),
    ("abc.xyz?ref=1", "abc.xyz?ref=1"),
    ("http://evil.tk/a", "http://evil.tk/a"),
    ("https://vi.wikipedia.org/wiki/Python,", "https://vi.wikipedia.org/wiki/Python"),
    ("www.example.com nha", "www.example.com"),
    ("login.bank.secure-check.info", "login.bank.secure-check.info"),
]

BAD = [
    "điểm 3.5 thôi",
    "bản v1.2 mới ra",
    "giá 1.000.000đ",
    "gửi file report.docx",
    "chạy main.py đi",
    "ảnh anh.jpg đẹp",
    "mail ten@gmail.com",
    "mail a.co@gmail.com",
    "ok.thanks",
    "hay.quá",
    "xong.Me đi ngủ",
    "làm ok.it nhé",
    "rất tốt.vn mình",
    "chờ... rồi tính",
    "TP.HCM mưa quá",
]


@pytest.mark.parametrize("text,link", GOOD)
def test_bat_duoc_link(text, link):
    assert extract_links(text) == [link]


@pytest.mark.parametrize("text", BAD)
def test_khong_bat_nham(text):
    assert extract_links(text) == []


def test_nhieu_link():
    assert extract_links("a.com và b.net/x") == ["a.com", "b.net/x"]


@pytest.mark.parametrize("link", [
    "garage-pirenne.be/index.php?id=1", "br-icloud.com.br", "abc.de/x",
    "192.168.10.5/bin.sh", "1.2.3.4:8080/a",
])
def test_duoi_quoc_gia_va_ip(link):
    assert extract_links(f"xem {link} nha") == [link]


@pytest.mark.parametrize("text", ["bản 1.2.3.4 mới", "lam.de ma", "toi.se di", "chay run.sh"])
def test_khong_bat_nham_them(text):
    assert extract_links(text) == []
