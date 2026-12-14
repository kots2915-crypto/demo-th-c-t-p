import re

# Đuôi được chấp nhận khi link KHÔNG có http/www
TLDS = frozenset(
    "com net org info biz xyz top club online site shop store vip icu cc io app dev "
    "link click live fun win buzz work life world pro asia tk ml cf gq ly gl gd vn ru "
    "cn uk jp kr edu gov mil eu br nl au fr gr mx ua cz ro es za hu ar dk cl sk id ir "
    "tr fm nz tv lt ie pt ee fi kz il th sg hk tw ph pk bg hr lv pe ec uy sa ae ng ke "
    "lk np bd kh mm ws su".split()
)
# Đuôi trùng từ thường (kể cả tiếng Việt không dấu): chỉ nhận khi có "/" phía sau
WORDLIKE_TLDS = frozenset(
    "me to in is it so do no us am ca be my la ma co ga ba ai de ve se si at ch pl".split()
)

LINK_RE = re.compile(
    r"""
    (?P<full>\b(?:https?://|www\.)[^\s<>"']+)
    |
    (?<![\w.-])
    (?P<ip>(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?/[^\s<>"']*)
    |
    (?<![\w.-])
    (?P<host>(?:[\w-]+\.)+(?P<tld>[a-z]+))
    (?![\w-])
    (?P<rest>(?::\d{1,5})?(?:[/?\#][^\s<>"']*)?)
    """,
    re.VERBOSE | re.IGNORECASE,
)
EMAIL_BEFORE = re.compile(r"[A-Za-z0-9._+-]@$")


def _is_bare_link(text, m):
    tld, host, rest = m["tld"], m["host"], m["rest"]
    has_path = "/" in rest
    if not has_path and not (tld.islower() or tld.isupper()):   # "xong.Me"
        return False
    if EMAIL_BEFORE.search(text[max(0, m.start() - 2):m.start()]):  # ten@gmail.com
        return False
    if text[m.end():m.end() + 1] == "@":                        # a.co@gmail.com
        return False
    if not host.isascii() and not has_path:                     # "tốt.vn"
        return False
    tld = tld.lower()
    return tld in TLDS or (tld in WORDLIKE_TLDS and has_path)


def split_links(text):
    """Trả về (danh sách link, phần chữ còn lại sau khi bỏ link)."""
    links, rest, last = [], [], 0
    for m in LINK_RE.finditer(text):
        if m["full"] or m["ip"] or _is_bare_link(text, m):
            links.append(m.group().rstrip(".,;:!?)\"'"))
            rest.append(text[last:m.start()])
            last = m.end()
    rest.append(text[last:])
    return links, " ".join(rest)


def extract_links(text):
    return split_links(text)[0]
