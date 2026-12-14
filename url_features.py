"""
Trích đặc trưng link từ chuỗi URL thô — DÙNG CHUNG cho đánh giá và Gateway.
Định nghĩa được suy ra và ĐỐI CHIẾU với cột tương ứng của urls_clean.csv
(xem validate_url_features.py). KHÔNG dùng orig_has_scheme / orig_has_https / is_https.

Chuẩn hóa (giống urls_clean): bỏ http(s):// và www. ở đầu.
"""
import re

FEATURES = ["url_len","domain_len","path_len","num_dots","num_hyphens","num_digits",
            "num_params","has_at","has_ip","num_subdomains","kw_count","special_ratio",
            "is_joomla_pattern"]
KEYWORDS = ["paypal","login","signin","bank","account","update","secure","verify",
            "confirm","password"]
_IP = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
_SCHEME = re.compile(r"^(https?://)?(www\.)?", re.I)

def clean_url(raw: str) -> str:
    return _SCHEME.sub("", (raw or "").strip(), count=1)

def get_domain(u: str) -> str:
    host = u.split("/", 1)[0]
    return host.split(":")[0].lower()

def extract(raw: str) -> dict:
    u = clean_url(raw)
    dom = get_domain(u)
    low = u.lower()
    n = max(len(u), 1)
    return {
        "url_len": len(u), "domain_len": len(dom), "path_len": len(u) - len(dom),
        "num_dots": u.count("."), "num_hyphens": u.count("-"),
        "num_digits": sum(c.isdigit() for c in u),
        "num_params": u.count("?") + u.count("&"),
        "has_at": int("@" in u), "has_ip": int(bool(_IP.match(dom))),
        "num_subdomains": max(0, dom.count(".") - 1),
        "kw_count": sum(low.count(k) for k in KEYWORDS),
        "special_ratio": round(sum(not c.isalnum() for c in u) / n, 3),
        "is_joomla_pattern": int("index.php?option=" in low),
        "_domain": dom, "_clean": u,
    }
