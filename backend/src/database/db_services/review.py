"""Expert review: decisions on rules, warnings, conditions and glossary terms.

Every decision is one function, one commit: the target row is locked, edits and the new
review_status are applied, and an append-only `review_decisions` row records who decided what,
with the edits as before -> after. Expertise checks are the caller's (services/review_policy.py);
the four-eyes rule for warnings is enforced here because it needs the stored author.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import (
    ApprovedWarning,
    Condition,
    ContraindicationRule,
    GlossaryTerm,
    ReviewDecision,
    ReviewDecisionKind,
    ReviewStatus,
    RuleAction,
    User,
)
from src.shared.constants import DECISION_STATUS
from src.shared.errors import ConflictError, ForbiddenError, NotFoundError

SIMPLE_TARGETS: dict[str, Any] = {"condition": Condition, "glossary": GlossaryTerm}


class FourEyesError(ForbiddenError):
    """The author of a warning text cannot approve it."""


def _apply_decision(target: Any, reviewer: User, decision: ReviewDecisionKind, now: datetime) -> None:
    target.review_status = ReviewStatus(DECISION_STATUS[decision.value])
    target.reviewed_by = reviewer.user_id
    target.reviewed_at = now


def _record(
    db: AsyncSession,
    target_type: str,
    target_id: str,
    reviewer: User,
    decision: ReviewDecisionKind,
    note: str | None,
    changes: dict,
) -> ReviewDecision:
    row = ReviewDecision(
        target_type=target_type,
        target_id=target_id,
        decision=decision,
        reviewer_id=reviewer.user_id,
        reviewer_expertise=reviewer.expertise.value if reviewer.expertise else "",
        note=note,
        changes=changes,
    )
    db.add(row)
    return row


async def decide_rule(
    db: AsyncSession,
    rule_id: uuid.UUID,
    reviewer: User,
    decision: ReviewDecisionKind,
    note: str | None,
    *,
    action: str | None = None,
    warning_key: str | None = None,
    modification_term_id: str | None = None,
) -> ContraindicationRule:
    """Optional edits (action, warning, alternative pose) go in with the decision. Commits."""
    rule = await db.scalar(
        select(ContraindicationRule).where(ContraindicationRule.rule_id == rule_id).with_for_update()
    )
    if rule is None:
        raise NotFoundError(f"Rule {rule_id} not found")
    changes: dict[str, list] = {}
    if action is not None and action != rule.action.value:
        changes["action"] = [rule.action.value, action]
        rule.action = RuleAction(action)
    if warning_key is not None and warning_key != rule.warning_key:
        if await db.get(ApprovedWarning, warning_key) is None:
            raise NotFoundError(f"Warning {warning_key!r} not found")
        changes["warning_key"] = [rule.warning_key, warning_key]
        rule.warning_key = warning_key
    if modification_term_id is not None and modification_term_id != rule.modification_term_id:
        if await db.get(GlossaryTerm, modification_term_id) is None:
            raise NotFoundError(f"Glossary term {modification_term_id!r} not found")
        changes["modification_term_id"] = [rule.modification_term_id, modification_term_id]
        rule.modification_term_id = modification_term_id
    _apply_decision(rule, reviewer, decision, datetime.now(UTC))
    _record(db, "rule", str(rule_id), reviewer, decision, note, changes)
    await db.commit()
    return rule


async def decide_simple(
    db: AsyncSession, target_type: str, key: str, reviewer: User, decision: ReviewDecisionKind, note: str | None
) -> Any:
    """Conditions and glossary terms: approve / reject / request changes, no edits. Commits."""
    model = SIMPLE_TARGETS[target_type]
    pk = model.__mapper__.primary_key[0]
    target = await db.scalar(select(model).where(pk == key).with_for_update())
    if target is None:
        raise NotFoundError(f"{target_type} {key!r} not found")
    _apply_decision(target, reviewer, decision, datetime.now(UTC))
    _record(db, target_type, key, reviewer, decision, note, {})
    await db.commit()
    return target


async def create_warning(
    db: AsyncSession,
    author: User,
    *,
    warning_key: str,
    text_tr: str,
    text_en_source: str | None,
    source_chunk_ids: list[uuid.UUID],
) -> ApprovedWarning:
    """A new warning text, pending until a different reviewer approves it. Commits."""
    if await db.get(ApprovedWarning, warning_key) is not None:
        raise ConflictError(f"Warning {warning_key!r} already exists")
    w = ApprovedWarning(
        warning_key=warning_key,
        text_tr=text_tr,
        text_en_source=text_en_source,
        source_chunk_ids=source_chunk_ids,
        authored_by=author.user_id,
    )
    db.add(w)
    await db.commit()
    return w


async def edit_warning(db: AsyncSession, key: str, editor: User, text_tr: str, note: str | None) -> ApprovedWarning:
    """New text = new version, back to pending, the editor becomes its author (so they cannot
    approve their own edit). Recorded as request_changes with the text diff. Commits."""
    w = await db.scalar(select(ApprovedWarning).where(ApprovedWarning.warning_key == key).with_for_update())
    if w is None:
        raise NotFoundError(f"Warning {key!r} not found")
    changes = {"text_tr": [w.text_tr, text_tr], "version": [w.version, w.version + 1]}
    w.text_tr, w.version, w.authored_by = text_tr, w.version + 1, editor.user_id
    w.review_status, w.reviewed_by, w.reviewed_at = ReviewStatus.pending, None, None
    _record(db, "warning", key, editor, ReviewDecisionKind.request_changes, note, changes)
    await db.commit()
    return w


async def decide_warning(
    db: AsyncSession, key: str, reviewer: User, decision: ReviewDecisionKind, note: str | None
) -> ApprovedWarning:
    """Four-eyes: the author of the current text cannot approve it. Commits."""
    w = await db.scalar(select(ApprovedWarning).where(ApprovedWarning.warning_key == key).with_for_update())
    if w is None:
        raise NotFoundError(f"Warning {key!r} not found")
    if decision == ReviewDecisionKind.approve and w.authored_by == reviewer.user_id:
        raise FourEyesError("The author of a warning text cannot approve it; another reviewer must")
    _apply_decision(w, reviewer, decision, datetime.now(UTC))
    _record(db, "warning", key, reviewer, decision, note, {"version": [w.version, w.version]})
    await db.commit()
    return w


# --- reading --------------------------------------------------------------------------------


@dataclass(slots=True)
class QueueItem:
    target_type: str
    target_id: str
    review_status: str
    summary: dict[str, Any]


async def _page(db: AsyncSession, base: Select, order: Any, offset: int, limit: int) -> tuple[list[Any], int]:
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (await db.scalars(base.order_by(*order).offset(offset).limit(limit))).all()
    return list(rows), total


def _rule_item(r: ContraindicationRule) -> QueueItem:
    return QueueItem(
        "rule",
        str(r.rule_id),
        r.review_status.value,
        {
            "condition": r.condition_code,
            "target": r.term_id or f"tag:{r.risk_tag}",
            "action": r.action.value,
            "basis": r.basis,
            "evidence_text": r.evidence_text,
            "warning_key": r.warning_key,
            "modification_term_id": r.modification_term_id,
            "source_chunk_ids": [str(c) for c in r.source_chunk_ids],
        },
    )


def _warning_item(w: ApprovedWarning) -> QueueItem:
    return QueueItem(
        "warning",
        w.warning_key,
        w.review_status.value,
        {
            "text_tr": w.text_tr,
            "text_en_source": w.text_en_source,
            "version": w.version,
            "authored_by": str(w.authored_by) if w.authored_by else None,
            "source_chunk_ids": [str(c) for c in w.source_chunk_ids],
        },
    )


def _condition_item(c: Condition) -> QueueItem:
    return QueueItem(
        "condition",
        c.condition_code,
        c.review_status.value,
        {
            "tr_label": c.tr_label,
            "en_label": c.en_label,
            "tr_aliases": c.tr_aliases,
            "en_aliases": c.en_aliases,
            "is_red_flag": c.is_red_flag,
        },
    )


def _glossary_item(t: GlossaryTerm) -> QueueItem:
    return QueueItem(
        "glossary",
        t.term_id,
        t.review_status.value,
        {
            "category": t.category,
            "sanskrit": t.display_sanskrit,
            "tr_name": t.tr_name,
            "en_names": t.en_names,
            "risk_tags": t.risk_tags,
        },
    )


async def queue(
    db: AsyncSession, target_type: str, status: ReviewStatus, *, offset: int, limit: int
) -> tuple[list[QueueItem], int]:
    """Items of one type in one status, with what a reviewer needs to judge them."""
    if target_type == "rule":
        R = ContraindicationRule
        rows, total = await _page(
            db, select(R).where(R.review_status == status), (R.condition_code, R.basis, R.rule_id), offset, limit
        )
        return [_rule_item(r) for r in rows], total
    if target_type == "warning":
        W = ApprovedWarning
        rows, total = await _page(db, select(W).where(W.review_status == status), (W.warning_key,), offset, limit)
        return [_warning_item(w) for w in rows], total
    if target_type == "condition":
        rows, total = await _page(
            db, select(Condition).where(Condition.review_status == status), (Condition.condition_code,), offset, limit
        )
        return [_condition_item(c) for c in rows], total
    G = GlossaryTerm
    rows, total = await _page(db, select(G).where(G.review_status == status), (G.term_id,), offset, limit)
    return [_glossary_item(t) for t in rows], total


async def decisions_for(db: AsyncSession, target_type: str, target_id: str) -> list[ReviewDecision]:
    return list(
        (
            await db.scalars(
                select(ReviewDecision)
                .where(ReviewDecision.target_type == target_type, ReviewDecision.target_id == target_id)
                .order_by(ReviewDecision.created_at)
            )
        ).all()
    )
