"""
B7: kiểm thử + đánh giá Gateway (chạy trên CPU, một tiến trình, TestClient trong cùng process).
PhoBERT KHÔNG được nạp (chưa có model trong sandbox) -> kết quả là cascade Tầng 0 + Tầng 1 + nhánh link.
"""
import os, sys, json, time, random
os.environ["MODERATION_API_KEY"] = "test-key-khong-dung-that"
DB = "/home/claude/content_moderation/data/b7/test_logs.db"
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

    # ------------------------------------------------------------------
    print("\n" + "="*70, "\nB. CASCADE CHỮ (Tầng 0 + Tầng 1) trên ViHSD Test & ViCTSD\n", "="*70, sep="")
    def run_text(texts):
        out = [pipeline.text_branch(M, t) for t in texts]
        return pd.DataFrame(out)
    te = pd.read_csv(f"{D}/vihsd_test.csv"); vc = pd.concat([pd.read_csv(f"{D}/b5/ViCTSD_{s}.csv") for s in ["train","valid","test"]])
    rows = []
    for name, df, tcol, lcol in [("ViHSD_test", te, "text", "label"), ("ViCTSD_10k", vc, "Comment", "Toxicity")]:
        o = run_text(df[tcol].tolist()); o["act"] = o.score.apply(pipeline.action_of)
        o["true"] = df[lcol].values if name == "ViHSD_test" else np.where(df[lcol].values == 1, "TOXIC", "CLEAN")
        tier1 = o[o.tier == "tier1"]
        esc = tier1.escalate_candidate.fillna(False).astype(bool).mean() if "escalate_candidate" in tier1 else 0
        print(f"\n{name}: n={len(o):,} | Tầng 0 xử lý {(o.tier=='tier0').mean()*100:.1f}% | "
              f"Tầng 1 xử lý {(o.tier=='tier1').mean()*100:.1f}% | tỷ lệ Tầng 1 'chưa chắc' (sẽ gọi PhoBERT) = {esc*100:.1f}% của request Tầng 1")
        for lab, g in o.groupby("true"):
            d = g.act.value_counts(normalize=True)
            print(f"  nhãn {lab:10s} n={len(g):5,}  block={d.get('block',0)*100:5.1f}%  flag={d.get('flag',0)*100:5.1f}%  allow={d.get('allow',0)*100:5.1f}%")
            rows.append(dict(bo=name, nhan=lab, n=len(g), block=d.get('block',0), flag=d.get('flag',0), allow=d.get('allow',0)))
        results[f"escalation_rate_{name}"] = float(esc)
    pd.DataFrame(rows).to_csv(f"{OUT}/b7_text_cascade_actions.csv", index=False)

    # ------------------------------------------------------------------
    print("\n" + "="*70, "\nC. LUỒNG TRỌN VẸN: comment giả chữ + link (link thuộc domain CHƯA thấy khi train)\n", "="*70, sep="")
    ut = pd.read_csv(f"{D}/urls_test.csv")
    ok = (~ut.url_clean.str.contains(r"[\s'\"<>\x00-\x1f]", regex=True, na=True)) & (ut.url_clean.str.len() <= 300) \
         & (~ut.domain.isin(pipeline.SHORTENERS)) & ut.domain.notna()
    ut = ut[ok]
    ben = ut[ut.type == "benign"].sample(200, random_state=42).url_clean.tolist()
    mal = ut[ut.type != "benign"].sample(200, random_state=42)
    clean_t = te[te.label == "CLEAN"].text.sample(200, random_state=42).tolist()
    hate_t = te[te.label == "HATE"].text.sample(200, random_state=42).tolist()
    tmpl = ["{t} Xem thêm tại {u}", "{t} - link: {u}", "{u} {t}", "{t} {u}"]
    mk = lambda t, u, i: tmpl[i % 4].format(t=" ".join(str(t).split()), u="https://" + u)
    cases = [("sach+link_lanh", clean_t[:100], ben[:100], "benign"), ("sach+link_doc", clean_t[100:], mal.url_clean.tolist()[:100], "mal"),
             ("hate+link_lanh", hate_t[:100], ben[100:], "benign"), ("hate+link_doc", hate_t[100:], mal.url_clean.tolist()[100:], "mal")]
    mal_type = dict(zip(mal.url_clean, mal.type)); recs = []
    for cname, ts, us, ul in cases:
        for i, (t, u) in enumerate(zip(ts, us)):
            body = mk(t, u, i); r = c.post("/moderate", json={"user_id": f"sim{i}", "content": body}, headers=H).json()
            recs.append(dict(case=cname, link_truth=ul, link_type=mal_type.get(u, "benign"), text_truth="CLEAN" if cname.startswith("sach") else "HATE",
                             action=r["action"], has_text_reason=any(x["type"]=="text" for x in r["reasons"]),
                             has_link_reason=any(x["type"]=="link" for x in r["reasons"]), content=body))
    mx = pd.DataFrame(recs); mx.to_csv(f"{OUT}/mixed_v2_results.csv", index=False)
    print(f"{len(mx)} comment; nhóm link: benign={sum(1 for r in recs if r['link_truth']=='benign')}, độc={sum(1 for r in recs if r['link_truth']=='mal')}")
    print("\nPhân bố hành động theo loại comment:")
    print(pd.crosstab(mx.case, mx.action, normalize="index").mul(100).round(1).reindex(columns=["allow","flag","block"], fill_value=0).to_string())
    lm = mx[mx.link_truth == "mal"]; lb = mx[mx.link_truth == "benign"]
    print(f"\nNhánh link (độc lập với chữ), link thuộc domain chưa thấy:")
    print(f"  link độc hại bị bắt (có reason 'link'): {lm.has_link_reason.mean()*100:.1f}%  (n={len(lm)})")
    print(f"  link lành bị gắn nhầm                 : {lb.has_link_reason.mean()*100:.1f}%  (n={len(lb)})")
    print("  Tỷ lệ bắt theo loại link độc:", lm.groupby("link_type").has_link_reason.mean().mul(100).round(1).to_dict())
    results["mixed_link_recall"] = float(lm.has_link_reason.mean()); results["mixed_link_false_flag"] = float(lb.has_link_reason.mean())

    # ------------------------------------------------------------------
    print("\n" + "="*70, "\nD. ĐỘ TRỄ (CPU, TestClient trong-process, KHÔNG PhoBERT, 1 luồng yêu cầu tuần tự)\n", "="*70, sep="")
    txt_only = te.text.sample(600, random_state=1).tolist()
    mixed_bodies = mx.content.sample(400, random_state=1).tolist()
    for b in txt_only[:20]: c.post("/moderate", json={"user_id":"w","content":str(b)}, headers=H)   # warm-up
    lat = []
    for kind, bodies in [("chu_thuan", txt_only), ("chu+link", mixed_bodies)]:
        for b in bodies:
            t0 = time.perf_counter(); r = c.post("/moderate", json={"user_id":"lat","content":str(b)}, headers=H)
            lat.append(dict(kind=kind, wall_ms=(time.perf_counter()-t0)*1000, server_ms=r.json()["latency_ms"]))
    L = pd.DataFrame(lat); L.to_csv(f"{OUT}/latency_raw.csv", index=False)
    rows = []
    for k, g in list(L.groupby("kind")) + [("tat_ca", L)]:
        row = dict(kind=k, n=len(g), server_mean=g.server_ms.mean(), server_p50=pct(g.server_ms,50), server_p95=pct(g.server_ms,95),
                   server_p99=pct(g.server_ms,99), wall_p95=pct(g.wall_ms,95)); rows.append(row)
        print(f"  {k:10s} n={len(g):4d} | server_ms: mean={row['server_mean']:.1f} p50={row['server_p50']:.1f} p95={row['server_p95']:.1f} p99={row['server_p99']:.1f} | wall_p95 (gồm ghi log)={row['wall_p95']:.1f} ms")
    pd.DataFrame(rows).to_csv(f"{OUT}/latency_summary.csv", index=False)

    final = c.get("/stats", headers=H).json(); print("\n/stats cuối:", json.dumps(final, ensure_ascii=False))
    results["stats"] = final

json.dump(results, open(f"{OUT}/b7_results.json", "w"), ensure_ascii=False, indent=1, default=float)
print("\nTEST CHỨC NĂNG THẤT BẠI:", fails if fails else "không có")
