"""
Pipeline kiểm duyệt nhiều tầng.
  Nhánh chữ : Tầng 0 (luật sinh từ train) -> Tầng 1 (TF-IDF+LR) -> Tầng 2 (PhoBERT, tùy chọn, chỉ khi Tầng 1 chưa chắc)
  Nhánh link: blocklist/whitelist -> giải mã link rút gọn (timeout, chống SSRF) -> XGBoost
  Quyết định: block >= T_BLOCK ; flag trong [T_FLAG, T_BLOCK) ; còn lại allow. Chữ+link -> lấy hành động nghiêm khắc nhất.
Các giá trị cấu hình (ngưỡng, FAIL_MODE...) là GIÁ TRỊ KHỞI ĐẦU, chưa được leader chốt.
"""
import ipaddress, os, pickle, re, socket, time, unicodedata, json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
import numpy as np, pandas as pd, httpx
from scipy.sparse import hstack
from url_features import extract, FEATURES, clean_url, get_domain
from link_extractor import split_links
from whitelist import hostname, is_whitelisted

HERE = Path(__file__).parent
_f = lambda k, d: float(os.environ.get(k, d))

class Config:
    T_FLAG = _f("T_FLAG", 0.20); T_BLOCK = _f("T_BLOCK", 0.98)  # chốt từ Validation (phương án B')          # ngưỡng khởi đầu của đề
    ESC_LOW = _f("ESC_LOW", 0.20); ESC_HIGH = _f("ESC_HIGH", 0.90)      # dải "chưa chắc" của Tầng 1 -> gọi PhoBERT
    TIER0_SCORE = 1.0
    FAIL_MODE = os.environ.get("FAIL_MODE", "flag")                   # allow|flag|block khi nhánh lỗi — CHƯA CHỐT
    UNRESOLVED_SHORTLINK = os.environ.get("UNRESOLVED_SHORTLINK", "flag")
    RESOLVE_TIMEOUT = _f("RESOLVE_TIMEOUT", 2.0); MAX_REDIRECTS = int(_f("MAX_REDIRECTS", 3))
    MAX_LINKS = 10
    MODEL_DIR = Path(os.environ.get("MODEL_DIR", HERE / "models"))
    PHOBERT_DIR = os.environ.get("PHOBERT_DIR", "")
    # Các domain host-nội-dung lớn bị lẫn trong blocklist sinh từ dữ liệu -> loại, cần người duyệt (xem báo cáo B4)
    BLOCKLIST_EXCLUDE_SUFFIXES = ("google.com", "googleapis.com")

SHORTENERS = {"bit.ly","tinyurl.com","t.co","goo.gl","is.gd","ow.ly","cutt.ly","rebrand.ly","buff.ly","shorturl.at","tiny.cc"}
SEVERITY = {"allow": 0, "flag": 1, "block": 2}
LABELS_4 = ["benign", "defacement", "phishing", "malware"]

def norm(t):  # GIỐNG normalize_text_tfidf ở B2 (giữ dấu tiếng Việt)
    if not isinstance(t, str): return ""
    t = unicodedata.normalize("NFC", t).lower()
    t = re.sub(r'https?://\S+|www\.\S+', '', t)
    t = re.sub(r'(\w)\.(\w)', r'\1\2', t)
    return re.sub(r'\s+', ' ', t).strip()

def policy_score(mode):  return {"allow": 0.0, "flag": Config.T_FLAG, "block": 1.0}[mode]
def action_of(s):        return "block" if s >= Config.T_BLOCK else ("flag" if s >= Config.T_FLAG else "allow")

class Models:
    def __init__(self, d=None):
        d = Path(d or Config.MODEL_DIR)
        ld = lambda n: pickle.load(open(d / n, "rb"))
        self.wv, self.cv, self.lr = ld("tfidf_word.pkl"), ld("tfidf_char.pkl"), ld("lr_tfidf.pkl")
        def ld_xgb(n):  # ưu tiên file .json (độc lập phiên bản/nền tảng), không có thì nạp .pkl
            j = d / n.replace(".pkl", ".json")
            if j.exists():
                from xgboost import XGBClassifier
                m = XGBClassifier(); m.load_model(str(j)); return m
            return ld(n)
        self.xgb4, self.xgbb = ld_xgb("xgb_4class.pkl"), ld_xgb("xgb_binary.pkl")
        self.tier0 = json.load(open(d / "tier0_rules.json", encoding="utf-8"))["rules"]
        ex = Config.BLOCKLIST_EXCLUDE_SUFFIXES
        bl = pd.read_csv(d / "blocklist.csv").domain.dropna().astype(str).str.lower()
        self.blocklist = {x for x in bl if not any(x == s or x.endswith("." + s) for s in ex)}
        self.whitelist = set(pd.read_csv(d / "whitelist.csv").domain.dropna().astype(str).str.lower())
        self.phobert = None
        if Config.PHOBERT_DIR and os.path.isdir(Config.PHOBERT_DIR):
            from phobert_tier import PhoBertTier
            self.phobert = PhoBertTier(Config.PHOBERT_DIR)

# ---------- giải mã link rút gọn (chống SSRF) ----------
def is_public_host(host, resolver=socket.getaddrinfo):
    try: ips = [ipaddress.ip_address(host)]
    except ValueError:
        try: ips = [ipaddress.ip_address(i[4][0]) for i in resolver(host, None)]
        except Exception: return False
    return bool(ips) and all(ip.is_global for ip in ips)

def resolve_shortlink(raw, client=None, is_public=is_public_host):
    """Tổng thời gian giải mã bị chặn bởi RESOLVE_TIMEOUT (không phải mỗi hop) để không phá p95."""
    url = raw if raw.lower().startswith("http") else "http://" + raw
    deadline = time.monotonic() + Config.RESOLVE_TIMEOUT
    own = client is None
    client = client or httpx.Client(follow_redirects=False)
    try:
        for _ in range(Config.MAX_REDIRECTS + 1):
            left = deadline - time.monotonic()
            if left <= 0: return None                                      # hết ngân sách thời gian
            if not is_public(urlparse(url).hostname or ""): return None   # chặn IP nội bộ/loopback/link-local
            r = client.head(url, timeout=left)
            if r.is_redirect and r.headers.get("location"):
                url = str(httpx.URL(url).join(r.headers["location"])); continue
            return url
        return None                                                        # quá nhiều redirect
    except Exception:
        return None
    finally:
        if own: client.close()

_POOL = ThreadPoolExecutor(max_workers=4)
def resolve_with_deadline(raw):
    """Giới hạn CỨNG tổng thời gian (timeout của httpx chỉ tính theo từng pha, không phải tổng)."""
    fut = _POOL.submit(resolve_shortlink, raw)
    try: return fut.result(timeout=Config.RESOLVE_TIMEOUT + 0.25)
    except Exception: return None

# ---------- nhánh chữ ----------
def text_branch(M, text):
    t = norm(text)
    if not t: return dict(score=0.0, label="CLEAN", tier="empty", escalated=False)
    hit = [w for w in set(re.findall(r"\w+", t)) if w in M.tier0]
    if hit: return dict(score=Config.TIER0_SCORE, label=M.tier0[hit[0]], tier="tier0", escalated=False)
    p = M.lr.predict_proba(hstack([M.wv.transform([t]), M.cv.transform([t])]))[0]
    cl = list(M.lr.classes_); s1 = 1 - p[cl.index("CLEAN")]
    label = max(("HATE", "OFFENSIVE"), key=lambda c: p[cl.index(c)])
    out = dict(score=float(s1), label=label, tier="tier1", escalated=False)
    if Config.ESC_LOW <= s1 < Config.ESC_HIGH:
        out["escalate_candidate"] = True
        if M.phobert:
            pb = M.phobert.proba(text)
            out.update(score=float(1 - pb["CLEAN"]), label=max(("HATE", "OFFENSIVE"), key=lambda c: pb[c]),
                       tier="tier2", escalated=True)
    return out

# ---------- nhánh link ----------
def score_one_link(M, raw):
    u = clean_url(raw); dom = get_domain(u); source = "model"
    if dom in SHORTENERS:
        final = resolve_with_deadline(raw)
        if final is None:
            return dict(score=policy_score(Config.UNRESOLVED_SHORTLINK), label="unresolved_shortlink", source="shortlink", url=raw)
        u = clean_url(final); dom = get_domain(u); source = "shortlink->model"
    if dom in M.blocklist or hostname(u) in M.blocklist: return dict(score=1.0, label="blocklist", source="blocklist", url=raw)
    if is_whitelisted(u, M.whitelist): return dict(score=0.0, label="benign", source="whitelist", url=raw)
    x = np.array([[extract(u)[f] for f in FEATURES]], dtype=float)
    s = float(M.xgbb.predict_proba(x)[0, 1]); label = "benign"
    if s >= Config.T_FLAG:
        p4 = M.xgb4.predict_proba(x)[0]; label = LABELS_4[1 + int(np.argmax(p4[1:]))]
    return dict(score=s, label=label, source=source, url=raw)

def link_branch(M, raws):
    best = dict(score=0.0, label="benign", source="none", url=None)
    for raw in raws[:Config.MAX_LINKS]:
        r = score_one_link(M, raw)
        if r["score"] > best["score"]: best = r
    return best

# ---------- bộ quyết định ----------
def moderate(M, user_id, content, context="comment"):
    t0 = time.perf_counter(); errors = []
    links, rest = split_links(content)
    try: tb = text_branch(M, rest)
    except Exception as e:
        errors.append("text:" + type(e).__name__)
        tb = dict(score=policy_score(Config.FAIL_MODE), label="ERROR", tier="error", escalated=False)
    lb = dict(score=0.0, label="benign", source="none", url=None)
    if links:
        try: lb = link_branch(M, links)
        except Exception as e:
            errors.append("link:" + type(e).__name__)
            lb = dict(score=policy_score(Config.FAIL_MODE), label="ERROR", source="error", url=None)
    ta, la = action_of(tb["score"]), action_of(lb["score"])
    action = ta if SEVERITY[ta] >= SEVERITY[la] else la
    reasons = []
    if ta != "allow": reasons.append({"type": "text", "label": tb["label"], "score": round(tb["score"], 4)})
    if la != "allow": reasons.append({"type": "link", "label": lb["label"], "score": round(lb["score"], 4)})
    lat = (time.perf_counter() - t0) * 1000
    resp = {"action": action, "reasons": reasons, "latency_ms": round(lat, 2)}
    log = dict(user_id=user_id, context=context, content=content[:500], action=action,
               text_score=tb["score"], text_label=tb["label"], text_tier=tb["tier"],
               link_score=lb["score"], link_label=lb["label"], link_source=lb.get("source"),
               n_links=len(links), escalate_candidate=int(bool(tb.get("escalate_candidate"))),
               errors=",".join(errors), latency_ms=lat)
    return resp, log
