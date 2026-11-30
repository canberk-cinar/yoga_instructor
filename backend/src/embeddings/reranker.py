"""Cross-encoder reranking.

A bi-encoder (bge-m3) embeds query and chunk separately; a cross-encoder reads
them *together* in one forward pass and outputs a relevance score. That is more
precise but costs one forward pass per (query, candidate) pair, so it only runs
on the top candidates of a cheaper retriever.

Cost on the dev CPU is the constraint: a 24-layer reranker (bge-reranker-v2-m3
size) needs ~33 s for 20 pairs in fp32, so only 12-layer "base" models are
considered here. Both candidates load with stock transformers (no remote code).
"""

from __future__ import annotations

import logging
import time

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

log = logging.getLogger(__name__)

RERANKERS = {
    # name -> license (checked on the Hub model card)
    "Alibaba-NLP/gte-multilingual-reranker-base": "apache-2.0",
    "BAAI/bge-reranker-base": "mit",
}


class CrossEncoderReranker:
    def __init__(self, model_name: str, *, max_length: int = 512, batch_size: int = 8) -> None:
        if model_name not in RERANKERS:
            raise ValueError(f"Unknown reranker {model_name!r}; choose from {sorted(RERANKERS)}")
        self.model_name = model_name
        self.max_length = max_length
        self.batch_size = batch_size
        started = time.perf_counter()
        self._tokenizer = AutoTokenizer.from_pretrained(model_name)
        # fp32: this CPU has no native bf16 (bf16 measured ~5.7x slower on long inputs).
        self._model = AutoModelForSequenceClassification.from_pretrained(model_name, dtype=torch.float32)
        self._model.eval()
        log.info("Loaded reranker %s in %.1fs", model_name, time.perf_counter() - started)

    @torch.inference_mode()
    def score(self, query: str, texts: list[str]) -> list[float]:
        """Relevance logit per text (higher = more relevant). Batches are sorted by
        length so padding stays small."""
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        scores = [0.0] * len(texts)
        for start in range(0, len(order), self.batch_size):
            idx = order[start : start + self.batch_size]
            enc = self._tokenizer(
                [query] * len(idx), [texts[i] for i in idx],
                padding=True, truncation="only_second", max_length=self.max_length, return_tensors="pt",
            )
            logits = self._model(**enc).logits.view(-1).float().tolist()
            for i, s in zip(idx, logits, strict=True):
                scores[i] = s
        return scores
