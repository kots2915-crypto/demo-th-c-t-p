"""python merge_whitelist.py <file Tranco .csv hoặc .zip>"""
import shutil, sys
from pathlib import Path
import pandas as pd
from whitelist import is_shared

models = Path(__file__).parent / "models"
current, backup = models / "whitelist.csv", models / "whitelist_before.csv"
if len(sys.argv) != 2:
    sys.exit(__doc__)
tranco = pd.read_csv(sys.argv[1], header=None, names=["rank", "domain"]).head(5000)
if not backup.exists():                       # giữ bản gốc; chạy lại không bị cộng dồn
    shutil.copy(current, backup)
old = set(pd.read_csv(backup).domain.dropna().str.lower())
top = set(tranco.domain.dropna().str.lower())
skipped = {d for d in top if is_shared(d)}
merged = old | (top - skipped)
pd.DataFrame({"domain": sorted(merged)}).to_csv(current, index=False)
bl = set(pd.read_csv(models / "blocklist.csv").domain.dropna().str.lower())
print(f"Tranco đọc: {len(top)} | bỏ vì là nơi ai cũng đăng được: {len(skipped)}")
print(f"Whitelist: {len(old)} -> {len(merged)}")
print(f"Trùng blocklist (blocklist vẫn được ưu tiên, nên xem lại): {sorted((top - skipped) & bl)}")
