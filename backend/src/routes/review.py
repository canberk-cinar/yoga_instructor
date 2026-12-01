"""Expert review panel (../../plan.md Phase 4, §8.3 step 3).

Reviewers (role `reviewer` with an expertise) decide on contraindication rules, warning texts,
condition labels and glossary entries; every decision is an append-only audit row. Admins can
read the queues and the history but decide nothing: judging health content is the experts' job.
After a decision that changes what the engine uses, the running agent's safety data is reloaded.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from src.auth.dependencies import CurrentUser, require_role
from src.composition import reload_safety
from src.config import get_settings
from src.database.db_services import review as review_db
from src.database.models import ReviewDecisionKind, ReviewStatus, UserRole
from src.routes.deps import AgentDep, DbDep
from src.schemas.common import Page
from src.schemas.review import (
    DecisionIn,
    DecisionOut,
    QueueItemOut,
    ReviewResultOut,
    RuleDecisionIn,
    WarningCreateIn,
    WarningEditIn,
)
from src.services.review_policy import check_can_review
from src.shared.constants import REVIEW_TARGETS

router = APIRouter(
    prefix="/api/v1/review",
    tags=["review"],
    dependencies=[Depends(require_role(UserRole.reviewer, UserRole.admin))],
)

TargetType = Annotated[str, Query(pattern="^(" + "|".join(REVIEW_TARGETS) + ")$")]
# Decisions on these change what the engine screens with or shows (glossary: risk tags, names).
RELOADS_ENGINE = {"rule", "warning", "glossary"}


async def _done(agent: Any, db: DbDep, target_type: str, target_id: str, review_status: str) -> ReviewResultOut:
    reloaded = False
    if target_type in RELOADS_ENGINE:
        reloaded = await reload_safety(agent, db, use_pending=get_settings().safety_use_pending_rules)
    return ReviewResultOut(
        target_type=target_type, target_id=target_id, review_status=review_status, engine_reloaded=reloaded
    )


@router.get("/queue", response_model=Page[QueueItemOut])
async def review_queue(
    db: DbDep,
    target_type: TargetType,
    review_status: ReviewStatus = ReviewStatus.pending,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[QueueItemOut]:
    items, total = await review_db.queue(db, target_type, review_status, offset=offset, limit=limit)
    return Page(
        items=[
            QueueItemOut(
                target_type=i.target_type, target_id=i.target_id, review_status=i.review_status, summary=i.summary
            )
            for i in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/history", response_model=list[DecisionOut])
async def review_history(
    db: DbDep, target_type: TargetType, target_id: Annotated[str, Query(max_length=128)]
) -> list[DecisionOut]:
    return [DecisionOut.model_validate(d) for d in await review_db.decisions_for(db, target_type, target_id)]


@router.post("/rules/{rule_id}/decision", response_model=ReviewResultOut)
async def decide_rule(
    user: CurrentUser, agent: AgentDep, db: DbDep, rule_id: uuid.UUID, req: RuleDecisionIn
) -> ReviewResultOut:
    check_can_review(user, "rule")
    rule = await review_db.decide_rule(
        db,
        rule_id,
        user,
        ReviewDecisionKind(req.decision),
        req.note,
        action=req.action,
        warning_key=req.warning_key,
        modification_term_id=req.modification_term_id,
    )
    return await _done(agent, db, "rule", str(rule_id), rule.review_status.value)


@router.post("/warnings", response_model=ReviewResultOut, status_code=status.HTTP_201_CREATED)
async def create_warning(user: CurrentUser, db: DbDep, req: WarningCreateIn) -> ReviewResultOut:
    """A new text starts pending; another health professional must approve it (four-eyes)."""
    check_can_review(user, "warning")
    w = await review_db.create_warning(
        db,
        user,
        warning_key=req.warning_key,
        text_tr=req.text_tr,
        text_en_source=req.text_en_source,
        source_chunk_ids=req.source_chunk_ids,
    )
    return ReviewResultOut(
        target_type="warning", target_id=w.warning_key, review_status=w.review_status.value, engine_reloaded=False
    )


@router.put("/warnings/{key}", response_model=ReviewResultOut)
async def edit_warning(user: CurrentUser, agent: AgentDep, db: DbDep, key: str, req: WarningEditIn) -> ReviewResultOut:
    """A new version goes back to pending (it leaves the replies until approved again)."""
    check_can_review(user, "warning")
    w = await review_db.edit_warning(db, key, user, req.text_tr, req.note)
    return await _done(agent, db, "warning", key, w.review_status.value)


@router.post("/warnings/{key}/decision", response_model=ReviewResultOut)
async def decide_warning(user: CurrentUser, agent: AgentDep, db: DbDep, key: str, req: DecisionIn) -> ReviewResultOut:
    check_can_review(user, "warning")
    w = await review_db.decide_warning(db, key, user, ReviewDecisionKind(req.decision), req.note)
    return await _done(agent, db, "warning", key, w.review_status.value)


@router.post("/conditions/{code}/decision", response_model=ReviewResultOut)
async def decide_condition(
    user: CurrentUser, agent: AgentDep, db: DbDep, code: str, req: DecisionIn
) -> ReviewResultOut:
    check_can_review(user, "condition")
    c = await review_db.decide_simple(db, "condition", code, user, ReviewDecisionKind(req.decision), req.note)
    return await _done(agent, db, "condition", code, c.review_status.value)


@router.post("/glossary/{term_id}/decision", response_model=ReviewResultOut)
async def decide_glossary(
    user: CurrentUser, agent: AgentDep, db: DbDep, term_id: str, req: DecisionIn
) -> ReviewResultOut:
    check_can_review(user, "glossary")
    t = await review_db.decide_simple(db, "glossary", term_id, user, ReviewDecisionKind(req.decision), req.note)
    return await _done(agent, db, "glossary", term_id, t.review_status.value)
