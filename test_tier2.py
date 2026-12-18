import os, sys, tempfile
os.environ["MODERATION_API_KEY"] = "test-key-khong-dung-that"
os.environ["GATEWAY_DB"] = os.path.join(tempfile.mkdtemp(), "t2_logs.db")
from fastapi.testclient import TestClient
from app import app, STATE

H = {"X-API-Key": "test-key-khong-dung-that"}
fails = []
def check(name, ok, detail=""):
    print(f" [{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: fails.append(name)

CASES = [
    ("T2-1 PhoBERT nang flag -> block", "Thằng xamlol. M k dùng hay dùng thì t care à", "block"),
    ("T2-2 PhoBERT ha flag -> allow", "tao thấy bên 200kg ngon hơn mà", "allow"),
]
with TestClient(app) as c:
    M = STATE["M"]
    assert M.phobert is not None, "PhoBERT CHUA NAP - kiem tra bien PHOBERT_DIR"
    n = {"calls": 0}
    orig = M.phobert.proba
    def counted(t):
        n["calls"] += 1
        return orig(t)
    M.phobert.proba = counted
    for name, text, expect in CASES:
        n["calls"] = 0
        r = c.post("/moderate", json={"user_id": "t2", "content": text}, headers=H).json()
        check(name + ": goi PhoBERT dung 1 lan", n["calls"] == 1, f"(goi {n['calls']} lan)")
        check(name + f": hanh dong sau Tang 2 = {expect}", r["action"] == expect, str(r))
        saved = M.phobert; M.phobert = None
        r0 = c.post("/moderate", json={"user_id": "t2", "content": text}, headers=H).json()
        M.phobert = saved
        check(name + ": neu tat PhoBERT thi chi la flag", r0["action"] == "flag", str(r0))
print("TEST TANG 2 THAT BAI:", fails if fails else "khong co")
sys.exit(1 if fails else 0)
