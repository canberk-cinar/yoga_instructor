"""Seed files of the safety layer (pure parsing, no DB): risk tags and design-matrix rules."""

from __future__ import annotations

import uuid
from pathlib import Path

import yaml

from src.config import SEEDS_DIR

RISK_TAGS_PATH = SEEDS_DIR / "risk_tags.yaml"
MATRIX_PATH = SEEDS_DIR / "contraindication_rules.yaml"
_NS = uuid.UUID("6f1f3c2e-4b55-4c47-9a2f-0c6f6c1d8e11")


def load_risk_tag_seed(path: Path = RISK_TAGS_PATH) -> tuple[set[str], dict[str, set[str]]]:
    """(high-risk tags, term_id -> tags)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    by_term: dict[str, set[str]] = {}
    for tag, terms in data["tags"].items():
        for t in terms:
            by_term.setdefault(t, set()).add(tag)
    return set(data["high_risk"]), by_term


def rule_id(basis: str, condition: str, target: str, action: str, chunk_id: str = "") -> uuid.UUID:
    """Deterministic: reloading a seed or re-running extraction updates rows instead of duplicating."""
    return uuid.uuid5(_NS, f"{basis}|{condition}|{target}|{action}|{chunk_id}")


def matrix_sources(path: Path = MATRIX_PATH) -> dict[uuid.UUID, tuple[str, ...]]:
    """rule_id -> section path of the sentence the rule quotes (resolved to chunk ids by the seed script)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {
        rule_id("design_matrix", r["condition"], r.get("term") or f"tag:{r['risk_tag']}", r["action"]): tuple(
            r["source_path"]
        )
        for r in data["rules"]
        if r.get("source_path")
    }


def matrix_rules(path: Path = MATRIX_PATH) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    out = []
    for r in data["rules"]:
        target = r.get("term") or f"tag:{r['risk_tag']}"
        out.append(
            {
                "rule_id": rule_id("design_matrix", r["condition"], target, r["action"]),
                "condition_code": r["condition"],
                "term_id": r.get("term"),
                "risk_tag": r.get("risk_tag"),
                "action": r["action"],
                "basis": "corpus" if r.get("evidence") else "design_matrix",
                "evidence_text": r.get("evidence"),
                "source_chunk_ids": [],
            }
        )
    return out
