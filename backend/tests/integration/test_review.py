"""Expert review panel: who may decide what, the audit trail, four-eyes on warning texts, admin
role management, and decisions reaching the running engine without a restart."""

import uuid

import pytest
from sqlalchemy import select

from src.agents.graph import ChatAgent
from src.agents.shared.fake_llm import FakeLLMProvider
from src.agents.shared.runtime import AgentContext
from src.composition import agent_ports
from src.database.db import SessionLocal
from src.database.db_services import safety as safety_db
from src.database.models import (
    ApprovedWarning,
    Condition,
    ContraindicationRule,
    Expertise,
    GlossaryTerm,
    RuleAction,
    UserRole,
)
from src.services.safety.runtime import SafetyData
from tests.factories import erase_archived, make_reviewer, make_user


@pytest.fixture
async def items():
    """A condition, a pose, a pending warning text and a pending rule that uses both (unique ids)."""
    s = uuid.uuid4().hex[:8]
    ids = {"cond": f"cond_{s}", "term": f"pose_{s}", "alt": f"alt_{s}", "warn": f"cond_{s}.pose.caution"}
    async with SessionLocal() as db:
        db.add(
            Condition(condition_code=ids["cond"], tr_label="Deneme durumu", en_label="Test condition", seed_version=1)
        )
        for t in (ids["term"], ids["alt"]):
            db.add(GlossaryTerm(term_id=t, category="asana", tr_name=f"Duruş {t}", glossary_version=1))
        db.add(ApprovedWarning(warning_key=ids["warn"], text_tr="Bu duruşu yavaş ve destekle yap."))
        await db.flush()
        rule = ContraindicationRule(
            rule_id=uuid.uuid4(),
            condition_code=ids["cond"],
            term_id=ids["term"],
            action=RuleAction.caution,
            basis="design_matrix",
            warning_key=ids["warn"],
        )
        db.add(rule)
        await db.commit()
        ids["rule"] = str(rule.rule_id)
    return ids


@pytest.fixture
def running_agent(client):
    app = client._transport.app
    app.state.agent = ChatAgent(
        AgentContext(**agent_ports(None), llm=FakeLLMProvider(), safety=SafetyData([], {}, set()))
    )
    yield app.state.agent
    app.state.agent = None


async def test_queue_access_by_role(client, items, member, admin):
    _, teacher = await make_reviewer(Expertise.yoga_teacher)
    q = "/api/v1/review/queue?target_type=rule"
    assert (await client.get(q, headers=member)).status_code == 403
    for h in (admin, teacher):
        r = await client.get(q + "&limit=200", headers=h)
        assert r.status_code == 200 and items["rule"] in {i["target_id"] for i in r.json()["items"]}
    rule = next(i for i in r.json()["items"] if i["target_id"] == items["rule"])
    assert rule["summary"]["condition"] == items["cond"] and rule["summary"]["action"] == "caution"
    assert (await client.get("/api/v1/review/queue?target_type=users", headers=admin)).status_code == 422


async def test_only_reviewers_with_the_right_expertise_decide(client, items, admin):
    _, teacher = await make_reviewer(Expertise.yoga_teacher)
    _, doctor = await make_reviewer(Expertise.health_professional)
    url = f"/api/v1/review/rules/{items['rule']}/decision"
    assert (await client.post(url, json={"decision": "approve"}, headers=admin)).status_code == 403
    r = await client.post(url, json={"decision": "approve"}, headers=teacher)
    assert r.status_code == 403 and "health_professional" in r.json()["detail"]
    g = f"/api/v1/review/glossary/{items['term']}/decision"
    assert (await client.post(g, json={"decision": "approve"}, headers=doctor)).status_code == 403
    assert (await client.post(g, json={"decision": "approve"}, headers=teacher)).json()["review_status"] == "approved"
    c = f"/api/v1/review/conditions/{items['cond']}/decision"
    r = await client.post(c, json={"decision": "request_changes", "note": "Etiket belirsiz"}, headers=doctor)
    assert r.json()["review_status"] == "needs_changes"


async def test_rule_decision_with_edits_is_audited(client, items, running_agent):
    doctor_user, doctor = await make_reviewer(Expertise.health_professional)
    url = f"/api/v1/review/rules/{items['rule']}/decision"
    body = {"decision": "approve", "action": "modify", "modification_term_id": items["alt"], "note": "Destekli"}
    r = await client.post(url, json=body, headers=doctor)
    assert r.status_code == 200 and r.json() == {
        "target_type": "rule",
        "target_id": items["rule"],
        "review_status": "approved",
        "engine_reloaded": True,
    }
    hist = (
        await client.get(f"/api/v1/review/history?target_type=rule&target_id={items['rule']}", headers=doctor)
    ).json()
    assert (
        len(hist) == 1 and hist[0]["decision"] == "approve" and hist[0]["reviewer_expertise"] == "health_professional"
    )
    assert hist[0]["changes"] == {"action": ["caution", "modify"], "modification_term_id": [None, items["alt"]]}
    assert hist[0]["reviewer_id"] == str(doctor_user.user_id) and hist[0]["note"] == "Destekli"
    async with SessionLocal() as db:
        rule = await db.get(ContraindicationRule, uuid.UUID(items["rule"]))
    assert rule.action == RuleAction.modify and rule.reviewed_by == doctor_user.user_id and rule.reviewed_at
    # the running engine has it now: approved, edited
    live = next(x for x in running_agent.ctx.safety.rules if x.rule_id == items["rule"])
    assert live.review_status == "approved" and live.action == "modify"

    bad = {"decision": "approve", "warning_key": "no.such.warning"}
    assert (await client.post(url, json=bad, headers=doctor)).status_code == 404
    missing = f"/api/v1/review/rules/{uuid.uuid4()}/decision"
    assert (await client.post(missing, json={"decision": "approve"}, headers=doctor)).status_code == 404


async def test_a_seed_reload_keeps_reviewed_rules(items):
    async with SessionLocal() as db:
        rule = await db.get(ContraindicationRule, uuid.UUID(items["rule"]))
        seed_row = {
            "rule_id": rule.rule_id,
            "condition_code": items["cond"],
            "term_id": items["term"],
            "action": RuleAction.exclude,
            "basis": "design_matrix",
        }
    async with SessionLocal() as db:  # pending: the seed may still change it
        await safety_db.upsert_rules(db, [seed_row])
    async with SessionLocal() as db:
        assert (await db.get(ContraindicationRule, rule.rule_id)).action == RuleAction.exclude
        r = await db.get(ContraindicationRule, rule.rule_id)
        r.review_status, r.action = "approved", RuleAction.caution  # as a decision would leave it
        await db.commit()
    async with SessionLocal() as db:
        await safety_db.upsert_rules(db, [seed_row])
    async with SessionLocal() as db:
        assert (await db.get(ContraindicationRule, rule.rule_id)).action == RuleAction.caution


async def test_warning_texts_need_a_second_reviewer(client, running_agent):
    _, a = await make_reviewer(Expertise.health_professional)
    _, b = await make_reviewer(Expertise.health_professional)
    key = f"test_{uuid.uuid4().hex[:8]}.inversion.exclude"
    new = {"warning_key": key, "text_tr": "Baş aşağı duruşlardan kaçın; önce doktoruna danış."}
    assert (await client.post("/api/v1/review/warnings", json=new, headers=a)).status_code == 201
    assert (await client.post("/api/v1/review/warnings", json=new, headers=b)).status_code == 409
    decide = f"/api/v1/review/warnings/{key}/decision"
    r = await client.post(decide, json={"decision": "approve"}, headers=a)
    assert r.status_code == 403 and "author" in r.json()["detail"]
    assert running_agent.ctx.safety.warning(key) is None  # pending texts never reach replies
    assert (await client.post(decide, json={"decision": "approve"}, headers=b)).json()["review_status"] == "approved"
    assert running_agent.ctx.safety.warning(key) == new["text_tr"]

    # b edits: a new version, pending again, out of the replies; b cannot approve their own edit
    edit = {"text_tr": "Baş aşağı duruşlardan kaçın; tansiyonun kontrol altında olsa bile."}
    r = await client.put(f"/api/v1/review/warnings/{key}", json=edit, headers=b)
    assert r.json()["review_status"] == "pending" and running_agent.ctx.safety.warning(key) is None
    assert (await client.post(decide, json={"decision": "approve"}, headers=b)).status_code == 403
    assert (await client.post(decide, json={"decision": "approve"}, headers=a)).status_code == 200
    assert running_agent.ctx.safety.warning(key) == edit["text_tr"]
    hist = (await client.get(f"/api/v1/review/history?target_type=warning&target_id={key}", headers=a)).json()
    assert [h["decision"] for h in hist] == ["approve", "request_changes", "approve"]
    assert hist[1]["changes"]["version"] == [1, 2]


async def test_failed_reload_fails_closed(client, items, running_agent, monkeypatch):
    _, doctor = await make_reviewer(Expertise.health_professional)

    async def broken(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(safety_db, "load_safety_data", broken)
    r = await client.post(f"/api/v1/review/rules/{items['rule']}/decision", json={"decision": "reject"}, headers=doctor)
    assert r.status_code == 200 and r.json()["engine_reloaded"] is False
    assert running_agent.ctx.safety is None  # personal-health answers refused until a reload works


async def test_admin_manages_reviewers(client, admin):
    user, headers = await make_user()
    url = f"/api/v1/admin/users/{user.user_id}"
    assert (await client.patch(url, json={"role": "reviewer"}, headers=admin)).status_code == 422
    assert (
        await client.patch(url, json={"role": "member", "expertise": "yoga_teacher"}, headers=admin)
    ).status_code == 422
    assert (await client.patch(url, json={"role": "admin"}, headers=admin)).status_code == 422
    r = await client.patch(url, json={"role": "reviewer", "expertise": "yoga_teacher"}, headers=admin)
    assert r.status_code == 200 and r.json()["expertise"] == "yoga_teacher"
    me = (await client.get("/api/v1/me", headers=headers)).json()["user"]
    assert me["role"] == "reviewer" and me["expertise"] == "yoga_teacher"  # next request, same token
    listed = (await client.get("/api/v1/admin/users?role=reviewer&limit=200", headers=admin)).json()
    assert str(user.user_id) in {u["user_id"] for u in listed["items"]}
    assert (await client.patch(url, json={"role": "member", "is_active": False}, headers=admin)).status_code == 200
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 401

    other_admin, _ = await make_user(UserRole.admin)
    r = await client.patch(f"/api/v1/admin/users/{other_admin.user_id}", json={"role": "member"}, headers=admin)
    assert r.status_code == 403 and "seed_admin" in r.json()["detail"]
    assert (
        await client.patch(f"/api/v1/admin/users/{uuid.uuid4()}", json={"role": "member"}, headers=admin)
    ).status_code == 404
    assert (await client.get("/api/v1/admin/users", headers=headers)).status_code == 401


async def test_reviewer_account_deletion_keeps_the_audit(client, items):
    reviewer, headers = await make_reviewer(Expertise.health_professional)
    await client.post(
        f"/api/v1/review/conditions/{items['cond']}/decision", json={"decision": "approve"}, headers=headers
    )
    assert (await client.delete("/api/v1/me", headers=headers)).status_code == 200
    await erase_archived(client, reviewer.user_id)
    async with SessionLocal() as db:
        from src.database.models import ReviewDecision

        rows = (await db.scalars(select(ReviewDecision).where(ReviewDecision.target_id == items["cond"]))).all()
        cond = await db.get(Condition, items["cond"])
    assert len(rows) == 1 and rows[0].reviewer_id is None and rows[0].reviewer_expertise == "health_professional"
    assert cond.review_status.value == "approved" and cond.reviewed_by is None


async def test_a_rejected_condition_is_still_recognised_as_health_data(test_database):
    """The coder also guards the consent gate, so review decisions must never narrow detection."""
    from sqlalchemy import update

    from src.database.db import SessionLocal
    from src.database.db_services import condition as condition_db
    from src.database.models import Condition, ReviewStatus
    from src.services.privacy.conditions import load_seed

    version, seed = load_seed()
    async with SessionLocal() as db:
        await condition_db.upsert_conditions(db, version, seed)
        await db.execute(
            update(Condition).where(Condition.condition_code == "asthma").values(review_status=ReviewStatus.rejected)
        )
        await db.commit()
        assert "asthma" in {c.code for c in await condition_db.load_conditions(db)}
        await db.execute(
            update(Condition).where(Condition.condition_code == "asthma").values(review_status=ReviewStatus.pending)
        )
        await db.commit()
