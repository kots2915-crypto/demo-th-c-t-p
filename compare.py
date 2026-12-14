"""python compare.py  (cần top-1m.csv.zip, mixed_v2_results.csv, urls_clean.csv trong gateway)"""
import pandas as pd
import pipeline
from whitelist import hostname, is_shared, suffixes


def with_subdomains(url, wl):
    host = hostname(url)
    if host in wl:
        return True
    return not is_shared(host) and any(s in wl for s in suffixes(host))


load = lambda p: set(pd.read_csv(p).domain.dropna().str.lower())
old = load("models/whitelist_before.csv")
tranco = pd.read_csv("top-1m.csv.zip", header=None, names=["rank", "domain"]).domain.str.lower()
top = lambda n: old | {d for d in tranco.head(n) if not is_shared(d)}
exact = lambda url, wl: hostname(url) in wl

mx = pd.read_csv("mixed_v2_results.csv")
d = pd.read_csv("urls_clean.csv", usecols=["url_clean", "type"]).dropna()
bad = d[d.type != "benign"].url_clean
M = pipeline.Models()

options = [("whitelist cũ, có subdomain", old, with_subdomains),
           ("Tranco 1000, chính xác", top(1000), exact),
           ("Tranco 1000, có subdomain", top(1000), with_subdomains),
           ("Tranco 5000, chính xác", top(5000), exact),
           ("Tranco 5000, có subdomain", top(5000), with_subdomains)]
for name, wl, match in options:
    M.whitelist, pipeline.is_whitelisted = wl, match
    hit = pd.Series([any(r["type"] == "link" for r in pipeline.moderate(M, "eval", c)[0]["reasons"])
                     for c in mx.content])
    wiki = pipeline.moderate(M, "eval", "https://wikipedia.org/wiki/Python")[0]["action"]
    print(f"{name:28s} bắt độc {hit[mx.link_truth == 'mal'].mean():.1%} | "
          f"nhầm lành {hit[mx.link_truth == 'benign'].mean():.1%} | "
          f"URL độc được cho qua {sum(match(u, wl) for u in bad)} | wikipedia: {wiki}")
