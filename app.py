"""API Gateway — POST /moderate. Chạy: MODERATION_API_KEY=... uvicorn app:app --host 0.0.0.0 --port 8000"""
import hmac, os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Header, HTTPException, Depends, BackgroundTasks
from pydantic import BaseModel, Field
import logs_db, pipeline

API_KEY = os.environ.get("MODERATION_API_KEY")
if not API_KEY:   # KHÔNG có khóa mặc định viết cứng (lỗi bảo mật của repo tham khảo)
    raise RuntimeError("Phải đặt biến môi trường MODERATION_API_KEY trước khi chạy Gateway.")
STATE = {}

@asynccontextmanager
async def lifespan(app):
    logs_db.init_db(); STATE["M"] = pipeline.Models(); yield

app = FastAPI(title="Content Moderation Gateway", lifespan=lifespan)

def auth(x_api_key: str = Header(default="", alias="X-API-Key")):
    if not hmac.compare_digest(x_api_key.encode(), API_KEY.encode()):
        raise HTTPException(status_code=401, detail="Thiếu hoặc sai X-API-Key")

class ModerateReq(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    content: str = Field(min_length=1, max_length=5000)
    context: str = Field(default="comment", max_length=32)

class ReviewReq(BaseModel):
    decision: str = Field(pattern="^(allow|block)$")

@app.get("/health")
def health():
    M = STATE.get("M")
    return {"status": "ok" if M else "loading", "phobert_loaded": bool(M and M.phobert),
            "thresholds": {"flag": pipeline.Config.T_FLAG, "block": pipeline.Config.T_BLOCK}}

@app.post("/moderate", dependencies=[Depends(auth)])
def moderate(req: ModerateReq, bg: BackgroundTasks):
    resp, log = pipeline.moderate(STATE["M"], req.user_id, req.content, req.context)
    bg.add_task(logs_db.log_request, log)
    return resp

@app.get("/stats", dependencies=[Depends(auth)])
def stats(): return logs_db.stats()

@app.get("/review", dependencies=[Depends(auth)])
def review(status: str = "pending"): return {"items": logs_db.review_list(status)}

@app.post("/review/{rid}", dependencies=[Depends(auth)])
def review_resolve(rid: int, req: ReviewReq):
    if not logs_db.review_resolve(rid, req.decision): raise HTTPException(404, "Không có mục chờ duyệt này")
    return {"ok": True}


# ---- Trang demo (chi la giao dien, can X-API-Key de goi /moderate) ----
from pathlib import Path as _Path
from fastapi.responses import FileResponse as _FileResponse

@app.get("/demo", include_in_schema=False)
def demo_page():
    return _FileResponse(_Path(__file__).parent / "demo.html")
