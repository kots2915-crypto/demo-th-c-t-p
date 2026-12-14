"""Dashboard Streamlit: streamlit run dashboard.py   (đọc cùng SQLite với Gateway; biến GATEWAY_DB)"""
import os, sqlite3
from pathlib import Path
import pandas as pd, streamlit as st
DB = Path(os.environ.get("GATEWAY_DB", Path(__file__).parent / "logs.db"))
st.set_page_config(page_title="Content Moderation Dashboard", layout="wide")
st.title("Dashboard kiểm duyệt nội dung")
if not DB.exists():
    st.warning(f"Chưa có file log: {DB}"); st.stop()
conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
df = pd.read_sql("SELECT * FROM moderation_logs", conn); conn.close()
if df.empty:
    st.info("Chưa có request nào."); st.stop()
df["time"] = pd.to_datetime(df.ts, unit="s")
c = st.sidebar
c.header("Bộ lọc")
actions = c.multiselect("Hành động", ["allow", "flag", "block"], default=["allow", "flag", "block"])
ctxs = c.multiselect("Context", sorted(df.context.dropna().unique()), default=sorted(df.context.dropna().unique()))
f = df[df.action.isin(actions) & df.context.isin(ctxs)]
n = max(len(df), 1)
a, b, d, e, g = st.columns(5)
a.metric("Tổng request", f"{len(df):,}")
b.metric("Block", f"{(df.action=='block').mean()*100:.1f}%")
d.metric("Flag (chờ duyệt)", f"{(df.action=='flag').mean()*100:.1f}%")
e.metric("Độ trễ p95 (ms)", f"{df.latency_ms.quantile(.95):.1f}")
g.metric("Request có lỗi nhánh", int((df.errors.fillna('') != '').sum()))
l, r = st.columns(2)
l.subheader("Phân bố hành động"); l.bar_chart(df.action.value_counts())
r.subheader("Request theo thời gian")
r.line_chart(df.set_index("time").resample("1min").size().rename("số request"))
l2, r2 = st.columns(2)
l2.subheader("Nhãn lý do (chữ)"); l2.bar_chart(df[df.action != "allow"].text_label.value_counts())
r2.subheader("Nguồn quyết định (link)"); r2.bar_chart(df[df.n_links > 0].link_source.value_counts())
st.subheader("Tầng xử lý chữ"); st.bar_chart(df.text_tier.value_counts())
st.subheader("Phân phối độ trễ (ms)"); st.bar_chart(pd.cut(df.latency_ms, bins=20).value_counts().sort_index().rename(lambda x: f"{x.left:.1f}"))
st.subheader("Hàng đợi duyệt tay (flag, đang chờ)")
q = df[df.review_status == "pending"].sort_values("ts", ascending=False)[["id","time","user_id","content","text_score","text_label","link_score","link_label"]].head(200)
st.dataframe(q, width="stretch")
st.caption("Duyệt/ra quyết định qua API: POST /review/{id} {\"decision\": \"allow\"|\"block\"}. Nội dung comment được lưu tối đa 500 ký tự.")
with st.expander("Dữ liệu lọc (200 dòng mới nhất)"): st.dataframe(f.sort_values("ts", ascending=False).head(200), width="stretch")
