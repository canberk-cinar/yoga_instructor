"""BAAI/bge-m3 dense embeddings (MIT license), run locally on CPU with transformers.

bge-m3's dense vector is the normalized hidden state of the [CLS] token
(see the model's 1_Pooling/config.json: pooling_mode_cls_token = true).
Queries need no instruction prefix, unlike e5-style models.

Only the dense head is used. bge-m3 also offers sparse (lexical weights) and
ColBERT (multi-vector) outputs; they are not loaded, which saves memory.

Memory: the Hub only publishes fp32 pickle weights (pytorch_model.bin, 2.3 GB).
Loading them with dtype=bfloat16 still materializes fp32 first: peak RSS measured
at ~3.8-4.1 GB on the dev machine. `save_local_copy()` writes a bf16 safetensors
copy once (1.1 GB); loading that peaks at ~1.4 GB (safetensors are memory-mapped)
and produces bit-identical vectors.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

import torch
from transformers import AutoModel, AutoTokenizer

log = logging.getLogger(__name__)

_DTYPES = {"float32": torch.float32, "bfloat16": torch.bfloat16}


class BgeM3Provider:
    dim = 1024

    def __init__(
        self,
        model_name: str = "BAAI/bge-m3",
        model_tag: str = "bge-m3-bf16",
        dtype: str = "bfloat16",
        max_length: int = 1024,
        batch_size: int = 8,
        local_path: Path | None = None,
    ) -> None:
        self.model_tag = model_tag
        self.max_length = max_length
        self.batch_size = batch_size
        started = time.perf_counter()
        local = local_path is not None and (local_path / "config.json").exists()
        if not local:
            log.warning(
                "No local copy at %s; loading %s from the Hub (fp32 weights, peak RAM ~4 GB). "
                "Run `python -m scripts.embeddings prepare-model` once to avoid this.",
                local_path,
                model_name,
            )
        source = str(local_path) if local else model_name
        # local_files_only: with a local copy the API starts without network access.
        self._tokenizer = AutoTokenizer.from_pretrained(source, local_files_only=local)
        # bfloat16 halves the weights (~2.3 GB -> ~1.1 GB); CPUs without native
        # bf16 still run it, just slower than fp32 per token.
        self._model = AutoModel.from_pretrained(source, dtype=_DTYPES[dtype], local_files_only=local)
        self._model.eval()
        log.info("Loaded %s (%s) in %.1fs", source, dtype, time.perf_counter() - started)

    def count_tokens(self, text: str) -> int:
        """Real token count (XLM-R tokenizer), including special tokens."""
        return len(self._tokenizer(text, truncation=False)["input_ids"])

    @torch.inference_mode()
    def _encode(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i : i + self.batch_size]
            enc = self._tokenizer(batch, padding=True, truncation=True, max_length=self.max_length, return_tensors="pt")
            cls = self._model(**enc).last_hidden_state[:, 0]
            # normalize in float32: bf16 has only ~3 significant digits
            vecs = torch.nn.functional.normalize(cls.float(), p=2, dim=-1)
            out.extend(vecs.tolist())
        return out

    def oversize(self, texts: list[str]) -> dict[int, int]:
        counts = ((i, self.count_tokens(t)) for i, t in enumerate(texts))
        return {i: n for i, n in counts if n > self.max_length}

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        # A truncated document vector silently drops the end of the chunk from search.
        # Queries are still truncated: their length is capped by the API schemas.
        if too_long := self.oversize(texts):
            raise ValueError(f"Texts over {self.max_length} tokens (index: tokens): {too_long}")
        return self._encode(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._encode([text])[0]


def save_local_copy(model_name: str, dtype: str, target: Path) -> Path:
    """Download once and store the weights in `dtype` as safetensors under `target`."""
    model = AutoModel.from_pretrained(model_name, dtype=_DTYPES[dtype])
    target.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(target, safe_serialization=True)
    AutoTokenizer.from_pretrained(model_name).save_pretrained(target)
    return target
