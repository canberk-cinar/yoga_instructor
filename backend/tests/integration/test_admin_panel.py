"""W10: admin roles and permissions, plan features, overrides, members, audit."""

from src.database.models import UserRole
from tests.factories import make_user


async def _admin_with(client, super_h, role: str):
    user, headers = await make_user()
    r = await client.post("/api/v1/admin/admins", json={"email": user.email, "role": role}, headers=super_h)
    assert r.status_code == 200, r.text
    return user, headers


async def test_roles_permissions_and_me(client):
    sup, super_h = await make_user(role=UserRole.admin)
    me = (await client.get("/api/v1/me", headers=super_h)).json()["admin"]
    assert me["role"] == "super" and "admin_manage" in me["perms"]
    _, member_h = await make_user()
    assert (await client.get("/api/v1/me", headers=member_h)).json()["admin"] is None
    assert (await client.get("/api/v1/admin/overview", headers=member_h)).status_code == 403

    support, support_h = await _admin_with(client, super_h, "support")
    assert sorted((await client.get("/api/v1/me", headers=support_h)).json()["admin"]["perms"]) == [
        "overview",
        "suspend",
        "users_view",
    ]
    assert (await client.get("/api/v1/admin/overview", headers=support_h)).status_code == 200
    denied = await client.put("/api/v1/admin/features", json={"changes": [{"plan": "free", "feature": "program_chat", "enabled": True}]},
                              headers=support_h)  # fmt: skip
    assert denied.status_code == 403 and denied.json()["detail"] == "permission_required:features_edit"
    # legacy platform endpoints stay super-only
    assert (await client.get("/api/v1/admin/metrics", headers=support_h)).status_code == 403
    assert (await client.get("/api/v1/admin/metrics", headers=super_h)).status_code == 200
    # support cannot grant roles; super can widen support
    assert (
        await client.post("/api/v1/admin/admins", json={"email": "x@example.com", "role": "hr"}, headers=support_h)
    ).status_code == 403
    widened = await client.put(
        "/api/v1/admin/roles/support/perms",
        json={"perms": ["overview", "users_view", "suspend", "log_view"]},
        headers=super_h,
    )
    assert widened.json()["support"] == ["log_view", "overview", "suspend", "users_view"]
    assert (await client.get("/api/v1/admin/audit", headers=support_h)).status_code == 200
    assert (await client.put("/api/v1/admin/roles/super/perms", json={"perms": []}, headers=super_h)).status_code == 403
    assert (
        await client.put("/api/v1/admin/roles/support/perms", json={"perms": ["nope"]}, headers=super_h)
    ).status_code == 422
    # put support back to the defaults for other tests
    await client.put(
        "/api/v1/admin/roles/support/perms", json={"perms": ["overview", "users_view", "suspend"]}, headers=super_h
    )

    # removing an admin role; the last super cannot be removed
    rows = (await client.patch(f"/api/v1/admin/admins/{support.user_id}", json={"role": None}, headers=super_h)).json()
    assert str(support.user_id) not in [r["user_id"] for r in rows]
    assert (await client.get("/api/v1/admin/overview", headers=support_h)).status_code == 403
    unknown = await client.post(
        "/api/v1/admin/admins", json={"email": "nobody@example.com", "role": "hr"}, headers=super_h
    )
    assert unknown.status_code == 404
    assert sup


async def test_plan_features_drive_entitlements_and_overrides(client):
    _, super_h = await make_user(role=UserRole.admin)
    finance, fin_h = await _admin_with(client, super_h, "finance")
    member, m_h = await make_user()
    assert (await client.get("/api/v1/me", headers=m_h)).json()["plan"]["features"] == []

    try:
        r = await client.put(
            "/api/v1/admin/features",
            json={"changes": [{"plan": "free", "feature": "program_chat", "enabled": True}]},
            headers=fin_h,
        )
        assert r.json()["free"]["program_chat"] is True
        detail = (await client.get(f"/api/v1/admin/accounts/{member.user_id}", headers=fin_h)).json()
        assert detail["features"] == ["program_chat"]
        bad = await client.put(
            "/api/v1/admin/features",
            json={"changes": [{"plan": "free", "feature": "shorts", "enabled": True}]},
            headers=fin_h,
        )
        assert bad.status_code == 422  # trainer feature on a member plan
    finally:
        await client.put(
            "/api/v1/admin/features",
            json={"changes": [{"plan": "free", "feature": "program_chat", "enabled": False}]},
            headers=fin_h,
        )

    # one user gets equipment programs without Premium; then back to the plan
    granted = (
        await client.put(
            f"/api/v1/admin/accounts/{member.user_id}/overrides",
            json={"feature": "equipment_program", "enabled": True},
            headers=fin_h,
        )
    ).json()
    assert granted["features"] == ["equipment_program"] and granted["overrides"] == {"equipment_program": True}
    reset = (
        await client.put(
            f"/api/v1/admin/accounts/{member.user_id}/overrides",
            json={"feature": "equipment_program", "enabled": None},
            headers=fin_h,
        )
    ).json()
    assert reset["features"] == [] and reset["overrides"] == {}

    # plan change by an admin: Premium for 30 days, then back to free
    premium = (
        await client.post(
            f"/api/v1/admin/accounts/{member.user_id}/plan",
            json={"audience": "member", "plan": "premium", "days": 30},
            headers=fin_h,
        )
    ).json()
    assert premium["member_plan"] == "premium" and set(premium["features"]) == {"program_chat", "equipment_program"}
    free = (
        await client.post(
            f"/api/v1/admin/accounts/{member.user_id}/plan", json={"audience": "member", "plan": "free"}, headers=fin_h
        )
    ).json()
    assert free["member_plan"] == "free"
    log = [a["action"] for a in (await client.get("/api/v1/admin/audit", headers=fin_h)).json()]
    assert {"features.update", "user.override", "user.plan"} <= set(log)
    assert finance


async def test_users_search_suspend_and_export(client):
    _, super_h = await make_user(role=UserRole.admin)
    _, sup_h = await _admin_with(client, super_h, "support")
    member, m_h = await make_user(email="ayse.kilic@example.com")
    found = (await client.get("/api/v1/admin/accounts?q=ayse.kilic", headers=sup_h)).json()
    assert [u["email"] for u in found] == ["ayse.kilic@example.com"] and found[0]["plan"] == "free"

    r = await client.post(
        f"/api/v1/admin/accounts/{member.user_id}/active", json={"active": False, "reason": "spam"}, headers=sup_h
    )
    assert r.json()["is_active"] is False
    assert (await client.get("/api/v1/me", headers=m_h)).status_code == 401  # blocked at once
    await client.post(f"/api/v1/admin/accounts/{member.user_id}/active", json={"active": True}, headers=sup_h)
    assert (await client.get("/api/v1/me", headers=m_h)).status_code == 200
    assert (
        await client.post(
            f"/api/v1/admin/accounts/{member.user_id}/plan",
            json={"audience": "member", "plan": "premium"},
            headers=sup_h,
        )
    ).status_code == 403
    assert (await client.get("/api/v1/admin/accounts.csv", headers=sup_h)).status_code == 403
    csv = await client.get("/api/v1/admin/accounts.csv", headers=super_h)
    assert csv.headers["content-type"].startswith("text/csv") and "ayse.kilic@example.com" in csv.text
    ov = (await client.get("/api/v1/admin/overview", headers=sup_h)).json()
    assert ov["members"] >= 1 and set(ov["usage"]) == {"ai_coach", "workouts", "programs", "bookings", "classes"}


async def test_hr_reviews_trainer_applications(client):
    from tests.integration.test_trainers import apply

    _, super_h = await make_user(role=UserRole.admin)
    _, hr_h = await _admin_with(client, super_h, "hr")
    _, fin_h = await _admin_with(client, super_h, "finance")
    applicant, a_h = await make_user()
    await apply(client, a_h)
    assert (await client.get("/api/v1/admin/trainer-applications", headers=fin_h)).status_code == 403
    items = (await client.get("/api/v1/admin/trainer-applications", headers=hr_h)).json()["items"]
    app_id = next(a["application_id"] for a in items if a["user_id"] == str(applicant.user_id))
    assert (
        await client.post(f"/api/v1/admin/trainer-applications/{app_id}/decision", json={"approve": True}, headers=hr_h)
    ).status_code == 200
    log = [a["action"] for a in (await client.get("/api/v1/admin/audit", headers=super_h)).json()]
    assert "trainer.approve" in log
