"""
check_env.py — chẩn đoán vì sao Gateway không khởi động được.
Đặt file này CÙNG THƯ MỤC với app.py rồi chạy:   python check_env.py
Script chỉ đọc, không sửa gì. Gửi toàn bộ output cho người hỗ trợ.
"""
import hashlib, importlib.metadata as md, os, platform, sys, traceback
from pathlib import Path

HERE = Path(__file__).parent
MODELS = HERE / "models"
EXPECTED = {  # SHA256 của bản gốc trong moderation_project.zip
    "lr_tfidf.pkl": "d0260a72ed0b68bfc5f79522eb0df2bc0e438204344d581cf020e66e9e56bf40",
    "tfidf_char.pkl": "0ab74d1194900d54dfca5639649486278c9f10bcee9fc7ce725a8db7b750ca16",
    "tfidf_word.pkl": "7d6e9e84e075602bef2f9f2ff58764571732109a6630b449213b14d91b923615",
    "xgb_4class.pkl": "aea47a6cd458f92b8889f2f3550a1706e07c8905360d884f025e68627c617b3b",
    "xgb_binary.pkl": "c4a5b84338b32db529587f2c639b2f5951bd35fa6a54ba85d78c1cbb9b78ba7e",
    "tier0_rules.json": "d66b8176f0ea4be73f583dcbc69984cab7784895cba47bcd64abac57a94d00bf",
    "blocklist.csv": "2a720380d0cf114eb0dd3c84c6b63faa0eb88adb4ed92b58c89610eb4b80d339",
    "whitelist.csv": "ce33cdba3877ccdf6c7d5ac55061fd923cd2b24e2c5f05ac351474140d6776cd",
}
def head(t): print("\n" + "=" * 70 + f"\n{t}\n" + "=" * 70)
def last_lines(n=6):
    return "\n".join("    " + l for l in traceback.format_exc().strip().splitlines()[-n:])

head("1. MÔI TRƯỜNG")
print("Python :", sys.version.split()[0], "|", platform.platform())
print("Thư mục:", HERE)
print("MODERATION_API_KEY:", "ĐÃ đặt" if os.environ.get("MODERATION_API_KEY") else "CHƯA đặt (app.py sẽ dừng ngay khi import)")

head("2. PHIÊN BẢN THƯ VIỆN so với requirements.txt")
req = HERE / "requirements.txt"
if req.exists():
    for line in req.read_text(encoding="utf-8").splitlines():
        if "==" in line and not line.startswith("#"):
            pkg, want = line.strip().split("==")
            try: have = md.version(pkg)
            except md.PackageNotFoundError: have = None
            print(f"  {pkg:14s} cần {want:8s} đang có {str(have):8s}", "OK" if have == want else "<<< LỆCH" if have else "<<< THIẾU")
else:
    print("  (không thấy requirements.txt)")

head("3. FILE MODEL: kích thước + SHA256 so với bản gốc")
for name, exp in EXPECTED.items():
    p = MODELS / name
    if not p.exists(): print(f"  {name:18s} KHÔNG TỒN TẠI"); continue
    got = hashlib.sha256(p.read_bytes()).hexdigest()
    print(f"  {name:18s} {p.stat().st_size:>9,} byte  ", "KHỚP bản gốc" if got == exp else f"<<< KHÁC bản gốc ({got[:12]}…)")

head("4. NẠP TỪNG FILE (nơi lỗi thường xuất hiện)")
import pickle
for name in ["tfidf_word.pkl", "tfidf_char.pkl", "lr_tfidf.pkl", "xgb_4class.pkl", "xgb_binary.pkl"]:
    try:
        with open(MODELS / name, "rb") as f: obj = pickle.load(f)
        print(f"  {name:18s} OK  ({type(obj).__module__}.{type(obj).__name__})")
    except Exception as e:
        print(f"  {name:18s} <<< LỖI {type(e).__name__}: {str(e)[:200]}"); print(last_lines())
try:
    import json, pandas as pd
    r = json.load(open(MODELS / "tier0_rules.json", encoding="utf-8"))["rules"]
    b = pd.read_csv(MODELS / "blocklist.csv"); w = pd.read_csv(MODELS / "whitelist.csv")
    print(f"  tier0/blocklist/whitelist OK  ({len(r)} luật, {len(b)} blocklist, {len(w)} whitelist)")
except Exception as e:
    print("  tier0/blocklist/whitelist <<< LỖI", type(e).__name__, str(e)[:200]); print(last_lines())

head("5. KHỞI TẠO ĐẦY ĐỦ pipeline.Models() (giống lúc app khởi động)")
sys.path.insert(0, str(HERE))
try:
    import pipeline
    M = pipeline.Models()
    print("  OK — nạp đủ model.  PhoBERT:", "đã nạp" if M.phobert else "không dùng (bình thường nếu chưa đặt PHOBERT_DIR)")
    resp, _ = pipeline.moderate(M, "u1", "đm cặc")
    print("  Thử 1 comment:", resp)
except Exception as e:
    print("  <<< LỖI", type(e).__name__, str(e)[:300]); print(last_lines(10))

head("6. QUYỀN GHI file logs.db (app tạo file này khi khởi động)")
import sqlite3, tempfile
try:
    tmp = HERE / "_ghi_thu.db"
    c = sqlite3.connect(tmp); c.execute("PRAGMA journal_mode=WAL"); c.execute("CREATE TABLE t(x)"); c.commit(); c.close()
    for ext in ["", "-wal", "-shm"]:
        try: os.remove(str(tmp) + ext)
        except FileNotFoundError: pass
    print("  OK — ghi được SQLite trong thư mục này")
except Exception as e:
    print("  <<< LỖI", type(e).__name__, str(e)[:200]); print(last_lines())

head("7. CHẠY ĐÚNG QUÁ TRÌNH KHỞI ĐỘNG CỦA APP (lấy traceback đầy đủ nếu lỗi)")
os.environ.setdefault("MODERATION_API_KEY", "khoa-thu-nghiem")
try:
    from fastapi.testclient import TestClient
    import app as app_module
    with TestClient(app_module.app) as client:
        print("  Khởi động OK. /health ->", client.get("/health").json())
except Exception as e:
    print("  <<< LỖI KHI KHỞI ĐỘNG:", type(e).__name__, str(e)[:300]); print(last_lines(14))
print("\nXong. Hãy gửi toàn bộ output ở trên.")
