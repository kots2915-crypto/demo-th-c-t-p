"""Log SQLite (PostgreSQL: đổi driver, giữ nguyên schema). Hàng đợi duyệt tay = các request action='flag'."""
import os, sqlite3, time, json
from contextlib import contextmanager
from pathlib import Path
DB_PATH = Path(os.environ.get("GATEWAY_DB", Path(__file__).parent / "logs.db"))

@contextmanager
def _c():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    try:
        conn.execute("PRAGMA journal_mode=WAL"); yield conn; conn.commit()
    finally: conn.close()

def init_db():
    with _c() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS moderation_logs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, user_id TEXT, context TEXT, content TEXT,
            action TEXT NOT NULL, text_score REAL, text_label TEXT, text_tier TEXT,
            link_score REAL, link_label TEXT, link_source TEXT, n_links INTEGER,
            escalate_candidate INTEGER, errors TEXT, latency_ms REAL,
            review_status TEXT DEFAULT NULL)""")
        c.execute("CREATE INDEX IF NOT EXISTS ix_ts ON moderation_logs(ts)")

def log_request(row):
    cols = ["user_id","context","content","action","text_score","text_label","text_tier","link_score",
            "link_label","link_source","n_links","escalate_candidate","errors","latency_ms"]
    with _c() as c:
        c.execute(f"INSERT INTO moderation_logs(ts,{','.join(cols)},review_status) VALUES(?,{','.join('?'*len(cols))},?)",
                  [time.time()] + [row[k] for k in cols] + ["pending" if row["action"] == "flag" else None])

def stats(last_n=5000):
    with _c() as c:
        by_action = dict(c.execute("SELECT action, COUNT(*) FROM moderation_logs GROUP BY action").fetchall())
        lat = [r[0] for r in c.execute("SELECT latency_ms FROM moderation_logs ORDER BY id DESC LIMIT ?", (last_n,))]
        pend = c.execute("SELECT COUNT(*) FROM moderation_logs WHERE review_status='pending'").fetchone()[0]
        errs = c.execute("SELECT COUNT(*) FROM moderation_logs WHERE errors!=''").fetchone()[0]
    q = lambda p: round(float(sorted(lat)[min(len(lat)-1, int(p*len(lat)))]), 2) if lat else None
    return {"total": sum(by_action.values()), "by_action": by_action, "pending_review": pend, "requests_with_errors": errs,
            "latency_ms": {"p50": q(.5), "p95": q(.95), "p99": q(.99), "n": len(lat)}}

def review_list(status="pending", limit=100):
    with _c() as c:
        rows = c.execute("SELECT id,ts,user_id,content,text_score,text_label,link_score,link_label,review_status "
                         "FROM moderation_logs WHERE review_status=? ORDER BY id DESC LIMIT ?", (status, limit)).fetchall()
    k = ["id","ts","user_id","content","text_score","text_label","link_score","link_label","review_status"]
    return [dict(zip(k, r)) for r in rows]

def review_resolve(rid, decision):
    with _c() as c:
        cur = c.execute("UPDATE moderation_logs SET review_status=? WHERE id=? AND review_status='pending'",
                        (f"resolved_{decision}", rid))
        return cur.rowcount > 0
