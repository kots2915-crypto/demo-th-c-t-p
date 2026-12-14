"""python evaluate.py mixed_v2_results.csv [urls_clean.csv]"""
import sys
from pathlib import Path
import pandas as pd
import pipeline, pipeline_old
from link_extractor import extract_links, split_links
from whitelist import is_whitelisted

load = lambda p: set(pd.read_csv(p).domain.dropna().str.lower())
mx = pd.read_csv(sys.argv[1])
M = pipeline.Models()
now = M.whitelist
before_file = Path(__file__).parent / "models" / "whitelist_before.csv"
before = load(before_file) if before_file.exists() else now
configs = [("code cũ + whitelist cũ", pipeline_old, before),
           ("code mới + whitelist cũ", pipeline, before)]
if before_file.exists():
    configs.append(("code mới + whitelist Tranco", pipeline, now))
else:
    print("(Chưa gộp Tranco: chưa có cấu hình whitelist mới)")

variants = {"gốc (có https://)": mx.content,
            "link trần (đã xóa https://)": mx.content.str.replace("https://", "", regex=False)}
for vname, contents in variants.items():
    print(f"\n== Bộ {vname}, n={len(mx)}")
    for name, mod, wl in configs:
        M.whitelist = wl
        hit = pd.Series([any(r["type"] == "link" for r in mod.moderate(M, "eval", c)[0]["reasons"])
                         for c in contents])
        mal, ben = hit[mx.link_truth == "mal"], hit[mx.link_truth == "benign"]
        print(f"  {name:28s} bắt link độc {mal.sum()}/{len(mal)} = {mal.mean():.1%} | "
              f"gắn nhầm link lành {ben.sum()}/{len(ben)} = {ben.mean():.1%}")

print("\n== Thử nhanh link phổ biến (code mới, whitelist hiện tại)")
M.whitelist = now
for u in ["https://wikipedia.org", "https://vi.wikipedia.org/wiki/Python", "youtube.com"]:
    print(f"  {u:40s} -> {pipeline.moderate(M, 'eval', u)[0]['action']}")

texts = [split_links(c)[1] for c in mx.content]
wrong = [x for t in texts for x in extract_links(t)]
print(f"\nBắt nhầm trên phần chữ của {len(texts)} comment (đã bỏ link): {len(wrong)} {wrong[:10]}")

if len(sys.argv) > 2:
    d = pd.read_csv(sys.argv[2], usecols=["url_clean", "type"]).dropna()
    s = d.sample(min(30000, len(d)), random_state=1)
    got = s.url_clean.map(lambda u: bool(extract_links(u)))
    print(f"\n== Tỷ lệ tách được URL viết trần (mẫu {len(s)} dòng urls_clean)")
    print(got.groupby(s.type).mean().map("{:.1%}".format).to_string())
    bad = d[d.type != "benign"]
    for name, wl in [("whitelist cũ", before), ("whitelist hiện tại", now)]:
        n = bad.url_clean.map(lambda u: is_whitelisted(u, wl)).sum()
        print(f"URL độc được whitelist cho qua ({name}): {n}/{len(bad)}")
