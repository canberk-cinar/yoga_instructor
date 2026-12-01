"""Lesson plan schema, deterministic baseline planner, validator and renderer.

The LLM chooses and orders practices from the pool it is given; it never decides what is
safe. Every plan — from the LLM or the baseline — passes `validate` (../../plan.md §9.5):
    P1  every practice is in the safe pool                      (critical)
    P3  total minutes within ±10 % of the requested duration
    P4  structure: warm-up -> asana -> savasana (savasana only at the end)
    P5  every practice at or below the user's level
    P8  every practice has a citation (attached here from the catalog, not by the LLM)
P2/P6/P7/P9/P10 need the safety rules, an LLM judge or an expert.
"""

from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel, Field

from src.services.lessons.catalog import CLOSING, LEVEL_RANK, Practice

Phase = Literal["warmup", "asana", "savasana"]
ORDER = {"warmup": 0, "asana": 1, "savasana": 2}
# Goal -> preferred postures / tags for the main part (ordering preference only; safety is the pool).
GOAL_PREFERENCE: dict[str, tuple[set[str], set[str]]] = {
    "flexibility": ({"seated", "kneeling"}, set()),
    "strength": ({"standing", "arm_support"}, set()),
    "stress": ({"supine", "seated", "kneeling"}, set()),
    "sleep": ({"supine", "seated"}, set()),
    "back": ({"prone", "supine"}, {"backbend"}),
    "balance": ({"standing"}, {"balance"}),
    "general": (set(), set()),
}
# Classic order of the main part: standing first, lying down last.
POSTURE_ORDER = {"standing": 0, "arm_support": 1, "kneeling": 2, "prone": 3, "seated": 4, "supine": 5}
_CONTEXT = re.compile(r"<context>\n(.*?)\n</context>", re.S)


class PlanItem(BaseModel):
    practice_id: str = Field(description="term_id from the pool, exactly")
    minutes: int = Field(ge=1, le=15)


class PlanPhase(BaseModel):
    phase: Phase
    items: list[PlanItem]


class LessonPlanDraft(BaseModel):
    title: str = Field(max_length=80)
    phases: list[PlanPhase]

    @classmethod
    def fake_response(cls, user: str) -> LessonPlanDraft:
        """FakeLLMProvider stand-in: the deterministic baseline on the context block."""
        m = _CONTEXT.search(user)
        if m is None:
            raise ValueError("planner message has no <context> block")
        ctx = json.loads(m.group(1))
        pool = {p["term_id"]: p for p in ctx["pool"]}
        return baseline_from_dicts(ctx["profile"], pool)


def _split_minutes(total: int) -> tuple[int, int, int]:
    savasana = min(10, max(3, round(total * 0.15)))
    warmup = max(2, round(total * 0.2))
    return warmup, total - warmup - savasana, savasana


def _spread(minutes: int, ids: list[str], per_item: int = 2) -> list[PlanItem]:
    n = max(1, min(len(ids), minutes // per_item))
    base, extra = divmod(minutes, n)
    return [PlanItem(practice_id=t, minutes=base + (1 if i < extra else 0)) for i, t in enumerate(ids[:n])]


def baseline_from_dicts(profile: dict, pool: dict[str, dict]) -> LessonPlanDraft:
    warm_t, main_t, rest_t = _split_minutes(int(profile["duration"]))
    warm = sorted(
        (t for t, p in pool.items() if p["warmup_ok"]), key=lambda t: (POSTURE_ORDER.get(pool[t]["posture"], 9), t)
    )
    postures, tags = GOAL_PREFERENCE.get(profile.get("goal", "general"), (set(), set()))
    main = [t for t in pool if t != CLOSING and t not in warm[:3]]
    main.sort(key=lambda t: (not (pool[t]["posture"] in postures or set(pool[t]["tags"]) & tags), t))
    chosen = main[: max(1, main_t // 2)]
    chosen.sort(key=lambda t: (POSTURE_ORDER.get(pool[t]["posture"], 9), t))
    phases = [
        PlanPhase(phase="warmup", items=_spread(warm_t, warm[:3])),
        PlanPhase(phase="asana", items=_spread(main_t, chosen)),
        PlanPhase(phase="savasana", items=[PlanItem(practice_id=CLOSING, minutes=rest_t)]),
    ]
    return LessonPlanDraft(title="Yoga dersi", phases=phases)


def pool_dicts(pool: dict[str, Practice]) -> dict[str, dict]:
    return {
        t: {
            "term_id": t,
            "name": f"{p.tr_name} ({p.sanskrit})",
            "level": p.level,
            "posture": p.posture,
            "tags": sorted(p.tags),
            "warmup_ok": p.warmup_ok,
        }
        for t, p in pool.items()
    }


def validate(plan: LessonPlanDraft, profile: dict, pool: dict[str, Practice]) -> list[str]:
    """Human-readable violations (fed back to the model on a revision)."""
    v: list[str] = []
    items = [(ph.phase, it) for ph in plan.phases for it in ph.items]
    for _, it in items:
        p = pool.get(it.practice_id)
        if p is None:
            v.append(f"P1: {it.practice_id!r} is not in the pool")
        elif p.level_rank > LEVEL_RANK[profile["level"]]:
            v.append(f"P5: {it.practice_id} is above level {profile['level']}")
        elif not p.citation_chunk_id:
            v.append(f"P8: {it.practice_id} has no citation")
    total, want = sum(it.minutes for _, it in items), int(profile["duration"])
    if abs(total - want) > max(1, round(want * 0.10)):
        v.append(f"P3: total {total} min, requested {want} min (±10 %)")
    phases = [ph.phase for ph in plan.phases if ph.items]
    if not phases or phases[0] != "warmup" or "asana" not in phases or phases[-1] != "savasana":
        v.append(f"P4: phases must be warmup -> asana -> savasana, got {phases}")
    if [ORDER[p] for p in phases] != sorted(ORDER[p] for p in phases):
        v.append("P4: phases out of order")
    for ph in plan.phases:
        if ph.phase == "savasana" and [it.practice_id for it in ph.items] != [CLOSING]:
            v.append("P4: the savasana phase must contain only savasana")
        if ph.phase != "savasana" and any(it.practice_id == CLOSING for it in ph.items):
            v.append("P4: savasana only at the end")
    return v


def render(
    plan: LessonPlanDraft, profile: dict, pool: dict[str, Practice], lang: str, defaulted: list[str]
) -> tuple[str, list[dict]]:
    """Markdown table + citations [n] to each pose's classification section."""
    labels = {"warmup": ("Isınma", "Warm-up"), "asana": ("Ana bölüm", "Main"), "savasana": ("Kapanış", "Closing")}
    i = 0 if lang == "tr" else 1
    head = "| Bölüm | Poz | Süre |\n|---|---|---|" if lang == "tr" else "| Part | Pose | Time |\n|---|---|---|"
    rows: list[str] = []
    citations: list[dict] = []
    numbers: dict[str, int] = {}
    for ph in plan.phases:
        for it in ph.items:
            p = pool[it.practice_id]
            cid = p.citation_chunk_id
            assert cid is not None  # safe_pool admits only citable practices (P8)
            if cid not in numbers:
                numbers[cid] = len(numbers) + 1
                citations.append(
                    {
                        "n": numbers[cid],
                        "chunk_id": cid,
                        "section_path": [p.sanskrit, "Classification and Level"],
                        "pages": "",
                        "safety_critical": False,
                    }
                )
            name = f"{p.tr_name} ({p.sanskrit})" if lang == "tr" else f"{p.en_name} ({p.sanskrit})"
            unit = "dk" if lang == "tr" else "min"
            rows.append(f"| {labels[ph.phase][i]} | {name} [{numbers[cid]}] | {it.minutes} {unit} |")
    total = sum(it.minutes for ph in plan.phases for it in ph.items)
    title = f"**{plan.title}** — {total} {'dk' if lang == 'tr' else 'min'}"
    md = f"{title}\n\n{head}\n" + "\n".join(rows)
    if defaulted:
        names = {"duration": ("süre", "duration"), "level": ("seviye", "level"), "goal": ("hedef", "goal")}
        fields = ", ".join(names[f][i] for f in defaulted)
        md += (
            ("\n\nVarsayılan kullanıldı: " if lang == "tr" else "\n\nDefaults used: ")
            + fields
            + (" (başlangıç, 20 dk, genel)." if lang == "tr" else " (beginner, 20 min, general).")
        )
    return md, citations
