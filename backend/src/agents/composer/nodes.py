"""Composer: turns the turn's outcome into the user-facing reply and `result`.

- abstain_responder: no sufficient evidence (after the corrective retry).
- output_guard (§8.4): on verified claims — removes treatment promises / diagnoses /
  medication advice, drops claims naming a practice the screener excluded unless they cite a
  safety-critical chunk, renders claims with numbered citations, puts screener decisions in
  front and a note at the end. Replies already set by other agents pass through (lesson plans
  get the medical note). Always writes `result`.
- memory_writer: short-term memory (this thread). Only the outbound form is stored; emergency,
  blocked and referral turns are redacted, because the router sends history to the LLM later.

Texts in static/{tr,en}.json are DRAFTS pending medical/legal review.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from langgraph.runtime import Runtime

from src.agents.shared.prompt_loader import get_agent_dir, load_prompts
from src.agents.shared.runtime import AgentContext, lang_of, traced
from src.agents.state import AgentState
from src.services.safety.output_guard import filter_claims
from src.services.safety.runtime import SafetyData
from src.shared.constants import SOURCE_LABELS

_AGENT_DIR = get_agent_dir(__file__)


def text(key: str, lang: str) -> str:
    return load_prompts(_AGENT_DIR, lang)[key]


def render_answer(draft: dict[str, Any], evidence: Sequence[Mapping[str, Any]], lang: str) -> tuple[str, list[dict]]:
    """Markdown with numbered citations, and the citation list. Numbers follow first use."""
    by_id = {e["chunk_id"]: e for e in evidence}
    numbers: dict[str, int] = {}
    lines = []
    for claim in draft["claims"]:
        refs = []
        for cid in claim["chunk_ids"]:
            numbers.setdefault(cid, len(numbers) + 1)
            refs.append(f"[{numbers[cid]}]")
        lines.append(f"- {claim['text']} {''.join(refs)}")
    if not draft["answerable"] and draft.get("missing_information"):
        lines.append(f"\n{text('partial', lang)} {draft['missing_information']}")
    citations = []
    for cid, n in numbers.items():
        e = by_id[cid]
        pages = e["page_start"] if e["page_end"] in (None, e["page_start"]) else f"{e['page_start']}-{e['page_end']}"
        citations.append(
            {
                "n": n,
                "chunk_id": cid,
                "section_path": e["section_path"],
                "pages": str(pages),
                "safety_critical": e["safety_critical"],
                # .get: evidence checkpointed before these keys existed
                "source": SOURCE_LABELS.get(e.get("source_id", "")),
                "collection": e.get("collection"),
            }
        )
    refs = [
        f"[{c['n']}] {' › '.join(filter(None, [c['source'], *c['section_path']]))} ({text('pages', lang)} {c['pages']})"
        for c in citations
    ]
    md = "\n".join(lines) + f"\n\n**{text('sources', lang)}**\n" + "\n".join(refs)
    if any(c["safety_critical"] for c in citations):
        md += f"\n\n{text('safety_note', lang)}"
    return md, citations


def safety_notes(safety: dict[str, Any], lang: str, data: SafetyData | None) -> list[str]:
    if safety.get("status") != "ok":
        return []
    name = (lambda t: data.name(t, lang)) if data else (lambda t: t)
    notes = []
    for action in ("exclude", "modify", "caution"):
        poses = [name(t) for t, d in safety["decisions"].items() if d["action"] == action]
        if poses:
            notes.append(text(f"safety_{action}", lang).format(poses=", ".join(poses)))
    if data and lang == "tr":  # approved texts exist in Turkish only (warning.text_tr)
        keys = dict.fromkeys(k for d in safety["decisions"].values() for k in d.get("warning_keys", []))
        notes.extend(w for k in keys if (w := data.warning(k)))
    if safety.get("mode") == "conservative" and not safety.get("practices"):
        notes.append(text("safety_conservative", lang))
    if notes and safety.get("use_pending"):
        notes.append(text("safety_draft", lang))
    return notes


def _result(state: AgentState, reply: str, kind: str, citations: list[dict], draft: dict | None) -> dict[str, Any]:
    draft = draft or {}
    return {
        "reply": reply,
        "reply_kind": kind,
        "language": lang_of(state),
        "citations": citations,
        "abstain_reason": draft.get("abstain_reason"),
        "model": draft.get("model"),
        "removed_claims": draft.get("removed_claims", []),
    }


@traced("abstain_responder")
async def abstain_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    lang = lang_of(state)
    if not (state.get("user_context") or {}).get("coach_ready", True):
        return {"reply": text("coach_not_ready", lang).format(name=runtime.context.coach.name), "reply_kind": "abstain"}
    return {"reply": text("abstain", lang), "reply_kind": "abstain"}


@traced("output_guard")
async def output_guard(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    lang = lang_of(state)
    if state.get("reply"):  # set by another agent: pass through
        reply, kind = state["reply"], state["reply_kind"]
        citations: list[dict] = []
        if kind == "lesson_plan":
            reply += f"\n\n{text('medical_note', lang)}"
            citations = (state.get("lesson") or {}).get("citations", [])
        return {"reply": reply, "result": _result(state, reply, kind, citations, state.get("draft"))}
    draft = state.get("draft")
    safety = state.get("safety") or {}
    excluded = {t for t, d in safety.get("decisions", {}).items() if d["action"] in ("exclude", "refer")}
    if draft and draft["claims"]:
        kept, removed = filter_claims(draft["claims"], state["evidence"], excluded, ctx.bridge)
        draft = {**draft, "claims": kept, "removed_claims": removed}
    if not draft or not draft["claims"]:
        reply = text("abstain", lang)
        if draft and draft.get("missing_information"):
            reply += f" {text('partial', lang)} {draft['missing_information']}"
        return {
            "reply": reply,
            "reply_kind": "abstain",
            "draft": draft,
            "result": _result(state, reply, "abstain", [], draft),
        }
    md, citations = render_answer(draft, state["evidence"], lang)
    notes = safety_notes(safety, lang, ctx.safety)
    if notes:
        md = "\n".join(notes) + "\n\n" + md
    if state.get("privacy", {}).get("personal_health"):
        md += f"\n\n{text('general_info', lang)}"
    elif state.get("intent") == "health_effect":
        md += f"\n\n{text('medical_note', lang)}"
    return {
        "reply": md,
        "reply_kind": "answer",
        "draft": draft,
        "result": _result(state, md, "answer", citations, draft),
    }


@traced("memory_writer")
async def memory_writer(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    kind = state.get("reply_kind")
    user = (
        "[redacted]"
        if kind in ("emergency", "general_mode", "referral")
        else state.get("outbound_message") or "[redacted]"
    )
    return {"messages": [{"role": "user", "content": user}, {"role": "assistant", "content": state["reply"]}]}
