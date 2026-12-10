"""W3: program generation, today, moving and swapping, workout logging, records and review."""

from datetime import date, datetime, timedelta

from tests.factories import make_user

MONDAY = date(2026, 12, 14)


async def _setup(client, headers, premium=True, **profile):
    body = {"coach": "atlas", "goals": ["muscle"], "level": "mid", "days_per_week": 4, "session_minutes": 45,
            "place": "home", "equipment": {"dumbbell": None, "band": None, "mat": None, "bench": None}, **profile}  # fmt: skip
    assert (await client.patch("/api/v1/me/profile", json=body, headers=headers)).status_code == 200
    if premium:  # equipment-based programs and swaps are Premium features
        assert (
            await client.post("/api/v1/subscription/trial", json={"plan": "premium"}, headers=headers)
        ).status_code == 201
    r = await client.post(f"/api/v1/program?start={MONDAY}", headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


async def test_program_today_and_week(client):
    _, headers = await make_user()
    assert (await client.get("/api/v1/program", headers=headers)).status_code == 404
    empty = (await client.get(f"/api/v1/today?on={MONDAY}", headers=headers)).json()
    assert empty["has_program"] is False and empty["session"] is None

    program = await _setup(client, headers)
    assert program["title"] == "Aralık programı" and len(program["sessions"]) == 16
    assert "pain_areas" not in program["params"]  # health data is not copied into the program
    first = program["sessions"][0]
    assert first["day_type"] == "upper" and first["items"][0]["name"] and first["items"][0]["cues"]

    today = (await client.get(f"/api/v1/today?on={MONDAY}", headers=headers)).json()
    assert today["session"]["session_id"] == first["session_id"]
    assert [d["status"] for d in today["week"]] == ["today", "planned", "rest", "planned", "planned", "rest", "rest"]
    assert today["week_planned"] == 4 and today["program_day"] == 1 and today["program_total"] == 16

    second = (await client.post(f"/api/v1/program?start={MONDAY}", headers=headers)).json()
    assert second["program_id"] != program["program_id"]  # the old one is archived, only one active


async def test_move_swaps_days_and_stays_inside_the_program(client):
    _, headers = await make_user()
    program = await _setup(client, headers)
    first, second = program["sessions"][0], program["sessions"][1]
    moved = await client.patch(
        f"/api/v1/program/sessions/{first['session_id']}",
        json={"scheduled_on": second["scheduled_on"]},
        headers=headers,
    )
    assert moved.status_code == 200 and moved.json()["scheduled_on"] == second["scheduled_on"]
    again = (await client.get("/api/v1/program", headers=headers)).json()
    dates = {s["session_id"]: s["scheduled_on"] for s in again["sessions"]}
    assert dates[second["session_id"]] == first["scheduled_on"]  # swapped
    outside = await client.patch(
        f"/api/v1/program/sessions/{first['session_id']}", json={"scheduled_on": "2030-01-01"}, headers=headers
    )
    assert outside.status_code == 409
    _, stranger = await make_user()
    assert (
        await client.patch(
            f"/api/v1/program/sessions/{first['session_id']}",
            json={"scheduled_on": second["scheduled_on"]},
            headers=stranger,
        )
    ).status_code == 404


async def test_alternatives_and_swap(client):
    _, headers = await make_user()
    program = await _setup(client, headers)
    session = program["sessions"][1]  # lower day
    alts = (
        await client.get(f"/api/v1/program/sessions/{session['session_id']}/alternatives?index=0", headers=headers)
    ).json()
    assert alts and all(a["exercise"] != session["items"][0]["exercise"] for a in alts)
    swapped = await client.post(
        f"/api/v1/program/sessions/{session['session_id']}/swap",
        json={"index": 0, "exercise": alts[0]["exercise"]},
        headers=headers,
    )
    assert swapped.status_code == 200 and swapped.json()["items"][0]["exercise"] == alts[0]["exercise"]
    bad = await client.post(
        f"/api/v1/program/sessions/{session['session_id']}/swap",
        json={"index": 0, "exercise": "deadlift"},
        headers=headers,
    )
    assert bad.status_code == 422  # no barbell at home


async def test_workout_log_records_and_suggested_load(client):
    _, headers = await make_user()
    program = await _setup(client, headers)
    session = program["sessions"][1]
    loaded = next(i for i in session["items"] if i["loadable"])
    start = datetime(2026, 12, 15, 18, 0)

    async def log(load, reps, day):
        body = {"session_id": session["session_id"], "started_at": (start + timedelta(days=day)).isoformat() + "Z",
                "finished_at": (start + timedelta(days=day, minutes=50)).isoformat() + "Z",
                "sets": [{"exercise": loaded["exercise"], "set_no": n, "reps": reps, "load_kg": load} for n in (1, 2, 3)]}  # fmt: skip
        r = await client.post("/api/v1/workouts", json=body, headers=headers)
        assert r.status_code == 201, r.text
        return r.json()

    first = await log(20, 10, 0)
    assert (
        first["duration_min"] == 50 and first["volume_kg"] == 600 and first["sets_done"] == 3 and first["records"] == []
    )
    review = await client.post(
        f"/api/v1/workouts/{first['log_id']}/review", json={"rpe": 6, "mood": "great"}, headers=headers
    )
    assert review.json()["adjustment"] == "Ağırlıklı hareketlerde +2,5 kg"

    program2 = (await client.get("/api/v1/program", headers=headers)).json()
    item = next(
        i
        for s in program2["sessions"]
        if s["session_id"] == session["session_id"]
        for i in s["items"]
        if i["exercise"] == loaded["exercise"]
    )
    assert item["suggested_load_kg"] == 22.5  # RPE 6 -> +2.5 kg
    assert next(s for s in program2["sessions"] if s["session_id"] == session["session_id"])["done"] is True

    second = await log(22.5, 10, 2)
    assert [r["exercise"] for r in second["records"]] == [loaded["exercise"]]  # heavier than before: a record

    today = (await client.get("/api/v1/today?on=2026-12-17", headers=headers)).json()
    assert today["streak_days"] == 1  # 15th and 17th: not consecutive


async def test_pain_in_review_needs_consent_and_then_restricts_upcoming_sessions(client):
    _, headers = await make_user()
    program = await _setup(client, headers)
    session = program["sessions"][0]
    now = datetime(2026, 12, 14, 18, 0)
    body = {
        "session_id": session["session_id"],
        "started_at": now.isoformat() + "Z",
        "finished_at": (now + timedelta(minutes=40)).isoformat() + "Z",
        "sets": [],
    }
    log = (await client.post("/api/v1/workouts", json=body, headers=headers)).json()

    no_consent = (
        await client.post(
            f"/api/v1/workouts/{log['log_id']}/review", json={"rpe": 7, "pain_areas": ["shoulder"]}, headers=headers
        )
    ).json()
    assert no_consent["pain_needs_consent"] is True and no_consent["workout"]["pain_areas"] == []
    assert "Omuz" not in no_consent["feedback"]

    for t in (await client.get("/api/v1/consent-texts")).json():
        await client.post(
            "/api/v1/me/consents",
            json={"scope": t["scope"], "text_version": t["version"], "text_sha256": t["sha256"]},
            headers=headers,
        )
    with_consent = (
        await client.post(
            f"/api/v1/workouts/{log['log_id']}/review", json={"rpe": 7, "pain_areas": ["shoulder"]}, headers=headers
        )
    ).json()
    assert with_consent["pain_needs_consent"] is False and "Omuz" in with_consent["feedback"]
    me = (await client.get("/api/v1/me", headers=headers)).json()
    assert me["profile"]["pain_areas"] == ["shoulder"]

    from src.services.training.library import load_library

    lib = load_library()
    after = (await client.get("/api/v1/program", headers=headers)).json()
    upcoming = [s for s in after["sessions"] if s["scheduled_on"] > "2026-12-10"]
    for s in upcoming:
        if s["scheduled_on"] <= date.today().isoformat():
            continue
        for i in s["items"]:
            assert "shoulder" not in lib[i["exercise"]].stress, (s["scheduled_on"], i["exercise"])


async def test_exercise_library_is_public(client):
    r = await client.get("/api/v1/exercises")
    assert r.status_code == 200 and len(r.json()) >= 60
