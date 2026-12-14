"""
B7: kiểm thử + đánh giá Gateway (chạy trên CPU, một tiến trình, TestClient trong cùng process).
PhoBERT KHÔNG được nạp (chưa có model trong sandbox) -> kết quả là cascade Tầng 0 + Tầng 1 + nhánh link.
Phần A trích nguyên từ b7_eval.py (chỉ đổi đường dẫn DB tạm). Chạy: python test_old.py
"""
import os, sys, json, time, random
os.environ["MODERATION_API_KEY"] = "test-key-khong-dung-that"
import tempfile
DB = os.path.join(tempfile.mkdtemp(), "test_logs.db")
for ext in ["", "-wal", "-shm"]:
    if os.path.exists(DB + ext): os.remove(DB + ext)
os.environ["GATEWAY_DB"] = DB
import numpy as np, pandas as pd, httpx
from fastapi.testclient import TestClient
import pipeline, logs_db
from app import app, STATE

D = "/home/claude/content_moderation/data"; OUT = f"{D}/b7"; rng = random.Random(42)
H = {"X-API-Key": "test-key-khong-dung-that"}
results = {}; fails = []
def check(name, ok, detail=""):
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {detail}"); 
    if not ok: fails.append(name)
    results.setdefault("functional", []).append({"test": name, "pass": bool(ok), "detail": detail})
pct = lambda a, p: float(np.percentile(a, p))

with TestClient(app) as c:
    M = STATE["M"]
    print("="*70, "\nA. KIỂM THỬ CHỨC NĂNG\n", "="*70, sep="")
    post = lambda body, h=H: c.post("/moderate", json=body, headers=h)
    check("thiếu API key -> 401", post({"user_id":"u1","content":"xin chào"}, {}).status_code == 401)
    check("sai API key -> 401", post({"user_id":"u1","content":"xin chào"}, {"X-API-Key":"sai"}).status_code == 401)
    check("content rỗng -> 422", post({"user_id":"u1","content":""}).status_code == 422)
    check("content > 5000 ký tự -> 422", post({"user_id":"u1","content":"a"*5001}).status_code == 422)
    r = post({"user_id":"u123","content":"Hôm nay trời đẹp quá, cảm ơn mọi người","context":"comment"}).json()
    check("comment sạch -> allow", r["action"] == "allow" and r["reasons"] == [], str(r))
    check("định dạng response đúng đặc tả", set(r) == {"action","reasons","latency_ms"})
    r = post({"user_id":"u9","content":"đm cặc"}).json()
    check("Tầng 0 (luật) -> block, reason type=text", r["action"] == "block" and r["reasons"][0]["type"] == "text", str(r))
    bl = sorted(M.blocklist)[0]; wl = sorted(M.whitelist)[0]
    r = post({"user_id":"u2","content":f"xem tại http://{bl}/"}).json()
    check("domain trong blocklist -> block (type=link)", r["action"] == "block" and r["reasons"][0]["type"] == "link", f"{bl} {r}")
    r = post({"user_id":"u2","content":f"xem tại http://{wl}/"}).json()
    check("domain trong whitelist -> allow", r["action"] == "allow", f"{wl} {r}")
    check("blocklist đã loại domain google.com/googleapis", not any(d.endswith(("google.com","googleapis.com")) for d in M.blocklist),
          f"blocklist={len(M.blocklist)}")
    r = post({"user_id":"u3","content":f"đm cặc http://{wl}/"}).json()
    check("chữ độc + link lành -> lấy hành động nghiêm khắc nhất (block)", r["action"] == "block")
    # --- giải mã link rút gọn + SSRF ---
    check("SSRF: chặn 127.0.0.1", pipeline.resolve_shortlink("http://127.0.0.1/x") is None)
    check("SSRF: chặn 192.168.x.x", pipeline.resolve_shortlink("http://192.168.1.1/a") is None)
    check("SSRF: chặn 169.254.169.254 (metadata cloud)", pipeline.resolve_shortlink("http://169.254.169.254/latest") is None)
    mock = httpx.Client(transport=httpx.MockTransport(lambda req:
        httpx.Response(301, headers={"location": "http://final.test/page?x=1"}) if req.url.host == "bit.ly"
        else httpx.Response(200)), follow_redirects=False)
    check("giải mã bit.ly theo redirect (mock)", pipeline.resolve_shortlink("bit.ly/abc", client=mock, is_public=lambda h: True) == "http://final.test/page?x=1")
    loop = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(302, headers={"location": "http://bit.ly/loop"})))
    check("vòng lặp redirect -> dừng, trả None", pipeline.resolve_shortlink("bit.ly/loop", client=loop, is_public=lambda h: True) is None)
    t0 = time.perf_counter(); r = post({"user_id":"u4","content":"xem http://bit.ly/abc123"}).json(); dt = time.perf_counter()-t0
    check("link rút gọn không giải mã được (offline) -> theo UNRESOLVED_SHORTLINK=flag", r["action"] == "flag", f"{r} ({dt*1000:.0f} ms)")
    # --- chế độ lỗi ---
    orig = M.lr.predict_proba
    M.lr.predict_proba = lambda X: (_ for _ in ()).throw(RuntimeError("giả lập lỗi"))
    r = post({"user_id":"u5","content":"một comment bình thường"}).json()
    M.lr.predict_proba = orig
    check("nhánh chữ lỗi -> áp dụng FAIL_MODE (flag), không trả 500", r["action"] == "flag" and r["reasons"][0]["label"] == "ERROR", str(r))
    s = c.get("/stats", headers=H).json()
    check("/stats hoạt động", s["total"] > 0, str({k: s[k] for k in ["total","by_action","requests_with_errors"]}))
    check("/review liệt kê mục flag", len(c.get("/review", headers=H).json()["items"]) >= 1)
    print(f"\n=> {sum(x['pass'] for x in results['functional'])}/{len(results['functional'])} test đạt")


print("TEST CHỨC NĂNG THẤT BẠI:", fails if fails else "không có")
sys.exit(1 if fails else 0)
