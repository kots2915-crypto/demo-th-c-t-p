import pytest
from whitelist import is_whitelisted

WL = {"wikipedia.org", "google.com", "en.wordpress.com"}


@pytest.mark.parametrize("url", [
    "wikipedia.org", "wikipedia.org/wiki/Python", "WIKIPEDIA.ORG/x",
    "google.com:443/a", "en.wordpress.com/x",
])
def test_cho_qua(url):
    assert is_whitelisted(url, WL)


@pytest.mark.parametrize("url", [
    "vi.wikipedia.org", "mail.google.com", "sites.google.com/view/nhan-qua",
    "evilwikipedia.org", "wikipedia.org.evil.tk", "evil.com/wikipedia.org",
    "evil.com?x=.google.com", "google.com@evil.com", "evil.com\\@google.com", "",
])
def test_khong_cho_qua(url):
    assert not is_whitelisted(url, WL)
