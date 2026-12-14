from urllib.parse import urlsplit

# Nơi ai cũng đăng được nội dung, hoặc dịch vụ rút gọn: KHÔNG tin theo subdomain
SHARED = frozenset("""
github.io gitlab.io blogspot.com wordpress.com weebly.com wixsite.com 000webhostapp.com
web.app firebaseapp.com appspot.com herokuapp.com netlify.app vercel.app pages.dev
workers.dev r2.dev amazonaws.com cloudfront.net azurewebsites.net windows.net
sites.google.com docs.google.com drive.google.com storage.googleapis.com forms.gle
dropbox.com dropboxusercontent.com altervista.org tripod.com angelfire.com
trycloudflare.com ngrok.io ngrok-free.app duckdns.org no-ip.org
bit.ly tinyurl.com t.co goo.gl is.gd ow.ly cutt.ly rebrand.ly buff.ly shorturl.at
tiny.cc rb.gy t.ly v.gd lnkd.in amzn.to j.mp bit.do fb.me wp.me t.me linktr.ee
""".split())


def hostname(url):
    """Host thật của link (đã bỏ http/www). Trả "" nếu không đọc chắc chắn được."""
    if "\\" in url:
        return ""
    try:
        return (urlsplit("http://" + url).hostname or "").rstrip(".")
    except ValueError:
        return ""


def suffixes(host):
    """a.b.com -> a.b.com, b.com (không bao giờ chỉ còn "com")."""
    p = host.split(".")
    return [".".join(p[i:]) for i in range(len(p) - 1)]


def is_shared(host):
    return any(s in SHARED for s in suffixes(host))


def is_whitelisted(url, whitelist):
    """Chỉ khớp CHÍNH XÁC host. Khớp subdomain làm giảm tỷ lệ bắt link độc (xem compare.py)."""
    return hostname(url) in whitelist - {""}
