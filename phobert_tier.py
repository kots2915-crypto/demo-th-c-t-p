"""Tầng 2 PhoBERT (suy luận CPU). CHƯA CHẠY trong sandbox (không có torch/GPU/model) — chạy ở máy của bạn."""
import os
class PhoBertTier:
    def __init__(self, model_dir, max_len=None):
        import torch
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        from pyvi import ViTokenizer
        self.torch, self.vt = torch, ViTokenizer
        self.max_len = int(max_len or os.environ.get("PHOBERT_MAX_LEN", 256))
        torch.set_num_threads(int(os.environ.get("TORCH_THREADS", 4)))
        tok_src = model_dir if os.path.exists(os.path.join(model_dir, "tokenizer_config.json")) else "vinai/phobert-base"
        self.tok = AutoTokenizer.from_pretrained(tok_src, use_fast=False)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_dir).eval()
        self.id2label = {int(k): v for k, v in self.model.config.id2label.items()}
    def proba(self, text):
        seg = self.vt.tokenize(text)                      # PHẢI tách từ, GIỮ dấu
        enc = self.tok(seg, return_tensors="pt", truncation=True, max_length=self.max_len)   # pad động
        with self.torch.no_grad():
            p = self.torch.softmax(self.model(**enc).logits, -1)[0].tolist()
        return {self.id2label[i]: p[i] for i in range(len(p))}
