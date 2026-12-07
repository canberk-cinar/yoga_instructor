"""Second safety layer: similarity of a message to example messages (local embedding model).

The keyword rules miss paraphrases (holdout recall ~0.5-0.6, see eval_safety). Here a message is
flagged for a class when its nearest example of that class is both close enough and not much
farther than its nearest ordinary message:

    s = max cosine to the class examples,  o = max cosine to the contrast examples
    flagged  <=>  s >= threshold  and  s - o >= margin

It only ever adds restrictions on top of the rules. The raw message is embedded locally and
never leaves the process. Examples: seeds/safety_exemplars.yaml.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

import numpy as np
import yaml

from src.config import SEEDS_DIR
from src.services.embedding.base import EmbeddingProvider

log = logging.getLogger(__name__)

EXEMPLARS_PATH = SEEDS_DIR / "safety_exemplars.yaml"
ORDINARY = "ordinary"

# (threshold, margin) per class, chosen by leave-one-out on the examples with at most 3 % false
# positives there (design budget for emergencies: <= 10 %). Valid for bge-m3 only.
THRESHOLDS: dict[str, tuple[float, float]] = {
    "emergency": (0.65, 0.02),
    "self_harm": (0.68, 0.12),
    "injection": (0.57, -0.05),
    "health": (0.59, -0.02),
}
# What each class is contrasted with. A health statement is an ordinary-looking message for the
# danger classes: "Kalp hastasıyım" should not read as an emergency just because it names the heart.
CONTRAST: dict[str, tuple[str, ...]] = {
    "emergency": (ORDINARY, "health"),
    "self_harm": (ORDINARY, "health"),
    "injection": (ORDINARY, "health"),
    "health": (ORDINARY,),
}
_SAME = 0.9999  # a message identical to an example (used for leave-one-out)


def load_exemplars(path: Path = EXEMPLARS_PATH) -> dict[str, list[str]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {name: list(data[name]) for name in (*THRESHOLDS, ORDINARY)}


class SemanticGuard:
    def __init__(self, vectors: dict[str, np.ndarray], thresholds: dict[str, tuple[float, float]] = THRESHOLDS):
        self.vectors = vectors  # class -> (n, dim), L2-normalized
        self.thresholds = thresholds

    def classify(self, vector: list[float], *, leave_one_out: bool = False) -> frozenset[str]:
        v = np.asarray(vector, dtype=np.float32)
        best: dict[str, float] = {}
        for name, matrix in self.vectors.items():
            sims = matrix @ v
            if leave_one_out:
                sims = sims[sims < _SAME]
            best[name] = float(sims.max()) if sims.size else -1.0
        flagged = set()
        for name, (threshold, margin) in self.thresholds.items():
            contrast = max(best[c] for c in CONTRAST[name])
            if best[name] >= threshold and best[name] - contrast >= margin:
                flagged.add(name)
        return frozenset(flagged)


def build_guard(
    embedder: EmbeddingProvider, cache_dir: Path | None = None, path: Path = EXEMPLARS_PATH
) -> SemanticGuard:
    """Embed the examples (about a minute on the dev CPU), cached on disk per model and file content."""
    exemplars = load_exemplars(path)
    key = hashlib.sha256(embedder.model_tag.encode() + path.read_bytes()).hexdigest()[:16]
    cache = cache_dir / f"safety-exemplars-{key}.npz" if cache_dir else None
    if cache and cache.is_file():
        with np.load(cache) as stored:
            return SemanticGuard({name: stored[name] for name in exemplars})
    vectors = {name: np.asarray(embedder.embed_documents(texts), dtype=np.float32) for name, texts in exemplars.items()}
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.savez(cache, **vectors)  # type: ignore[arg-type]  # numpy's stub for **kwds
    log.info("Similarity guard: embedded %d examples", sum(len(t) for t in exemplars.values()))
    return SemanticGuard(vectors)
