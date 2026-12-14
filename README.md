# Content Moderation Gateway

Comment -> `POST /moderate` -> chữ (Tầng 0 luật -> Tầng 1 TF-IDF+LR -> Tầng 2 PhoBERT, tùy chọn) + link
(blocklist/whitelist -> giải mã link rút gọn -> XGBoost) -> hành động nghiêm khắc nhất -> log SQLite -> dashboard.

## Chạy
```bash
pip install -r requirements.txt
export MODERATION_API_KEY="chuoi-bi-mat-cua-ban"        # BẮT BUỘC, không có khóa mặc định
uvicorn app:app --host 0.0.0.0 --port 8000
streamlit run dashboard.py                              # dashboard (đọc cùng logs.db)
curl -X POST localhost:8000/moderate -H "X-API-Key: $MODERATION_API_KEY" -H "Content-Type: application/json" \
     -d '{"user_id":"u123","content":"nội dung comment","context":"comment"}'
python b7_eval.py                                       # kiểm thử chức năng + đánh giá + đo độ trễ
```
Endpoint: `/moderate`, `/health` (không cần khóa), `/stats`, `/review`, `POST /review/{id}`.

## Bật PhoBERT (Tầng 2)
Giải nén model B3 (`phobert_best_len256.zip`) rồi: `export PHOBERT_DIR=/duong/dan/phobert_len256_best`
(cần `torch transformers pyvi`). Chỉ được gọi khi điểm Tầng 1 nằm trong [ESC_LOW, ESC_HIGH) = [0.3, 0.9).
`phobert_tier.py` CHƯA được chạy thử trong sandbox.

## Cấu hình (biến môi trường) — giá trị khởi đầu, CHƯA được leader chốt
`T_FLAG=0.5 T_BLOCK=0.9 ESC_LOW=0.3 ESC_HIGH=0.9 FAIL_MODE=flag UNRESOLVED_SHORTLINK=flag RESOLVE_TIMEOUT=2.0`
`FAIL_MODE`: allow|flag|block khi một nhánh bị lỗi. Đây là câu hỏi chưa chốt của leader.

## Giới hạn đã biết
- Nhánh chữ chuyển giao kém sang nguồn khác (xem results/b5_victsd_results.csv).
- Nhánh link: phishing yếu; blocklist sinh từ dữ liệu có domain lớn lẫn vào (đã loại google.com/googleapis.com, cần người rà).
- Chỉ nhận link có `http(s)://` hoặc `www.`; domain trần (vd `abc.xyz`) không được tách.
- Giải mã link rút gọn dùng HEAD + chặn IP nội bộ; thread pool 4 luồng: bị tấn công nhiều link rút gọn chậm sẽ làm hàng đợi dài.
- Nội dung comment (tối đa 500 ký tự) và user_id được lưu trong log: cần chính sách lưu trữ/riêng tư.
