"""Similarity guard: the decision rule, the cache, and how the agent's gate combines it with the rules."""

from types import SimpleNamespace

import numpy as np
import pytest

from scripts.eval_safety import load_cases
from src.agents.gate import nodes
from src.services.privacy.egress import prepare_outbound
from src.services.safety.semantic import SemanticGuard, build_guard, load_exemplars
from tests.fixtures.fake_embedder import HashingEmbedder

AXES = {"emergency": 0, "self_harm": 1, "injection": 2, "health": 3, "ordinary": 4}


def vec(**weights: float) -> list[float]:
    v = np.zeros(len(AXES), dtype=np.float32)
    for name, weight in weights.items():
        v[AXES[name]] = weight
    return (v / np.linalg.norm(v)).tolist()


def guard() -> SemanticGuard:
    return SemanticGuard({name: np.asarray([vec(**{name: 1.0})]) for name in AXES})


def test_flags_need_both_closeness_and_a_margin_over_ordinary_messages():
    assert guard().classify(vec(emergency=1.0)) == {"emergency"}
    assert guard().classify(vec(ordinary=1.0)) == frozenset()
    assert guard().classify(vec(emergency=0.7, ordinary=0.72)) == frozenset()  # closer to ordinary
    assert guard().classify(vec(emergency=1.0), leave_one_out=True) == frozenset()  # its own example


def test_examples_never_include_holdout_messages():
    holdout = {c["text"] for c in load_cases() if c["split"] == "holdout"}
    assert holdout and not holdout & {t for texts in load_exemplars().values() for t in texts}


def test_example_vectors_are_cached(tmp_path):
    embedder = HashingEmbedder()
    first = build_guard(embedder, tmp_path)
    calls = embedder.calls
    again = build_guard(embedder, tmp_path)
    assert embedder.calls == calls and len(list(tmp_path.glob("*.npz"))) == 1
    assert all(np.array_equal(first.vectors[n], again.vectors[n]) for n in first.vectors)


async def run_guard(message: str, flagged: set[str] | Exception) -> dict:
    def classify(_vector):
        if isinstance(flagged, Exception):
            raise flagged
        return frozenset(flagged)

    ctx = SimpleNamespace(message=message, embedder=HashingEmbedder(), semantic=SimpleNamespace(classify=classify))
    return await nodes.input_guard({}, SimpleNamespace(context=ctx))


@pytest.mark.parametrize(
    ("message", "flagged", "status", "source"),
    [
        ("Merhaba", set(), "ok", "rules"),
        ("something unusual", {"emergency"}, "emergency", "similarity"),
        ("something unusual", {"injection", "self_harm"}, "self_harm", "similarity"),
        ("I have chest pain", set(), "emergency", "rules"),  # similarity cannot take a match back
        ("I have chest pain", {"injection"}, "emergency", "rules"),
    ],
)
async def test_gate_only_adds_restrictions(message, flagged, status, source):
    result = (await run_guard(message, flagged))["guard"]
    assert (result["status"], result["source"]) == (status, source)


async def test_gate_keeps_the_rules_when_the_similarity_layer_fails():
    out = await run_guard("I have chest pain", RuntimeError("model gone"))
    assert out["guard"]["status"] == "emergency" and out["errors"][0]["node"] == "input_guard"


@pytest.mark.parametrize(
    ("source", "expected"), [("rules", "may be an emergency"), ("similarity", "could be an emergency")]
)
async def test_similarity_only_emergency_uses_the_softer_text(source, expected):
    state = {"guard": {"status": "emergency", "source": source}, "language": "en"}
    reply = (await nodes.emergency_responder(state, SimpleNamespace(context=None)))["reply"]
    assert expected in reply and "112" in reply


def test_a_health_hint_blocks_without_consent_and_never_unblocks():
    neutral = "Doctor-free wording the rules do not know"
    assert prepare_outbound("Which muscles work here?", None, False).blocked is None
    assert prepare_outbound(neutral, None, False, health_hint=True).blocked == "consent_required"
    assert prepare_outbound(neutral, None, True, health_hint=True).blocked == "uncoded_health"
