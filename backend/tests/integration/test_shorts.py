"""W9b: upload a lesson video, background analysis, clips (9:16 render), member consent, portfolio, retention."""

import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import update

from src.database.db import SessionLocal
from src.database.db_services import housekeeping
from src.database.db_services import shorts as shorts_db
from src.database.models import ShortsSource, UserRole
from tests.factories import make_user
from tests.integration.test_trainers import approved_trainer

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")


@pytest.fixture(scope="module")
def lesson_video(tmp_path_factory) -> Path:
    """24 s, 320x240, a moving test pattern with a tone: small and quick to process."""
    path = tmp_path_factory.mktemp("video") / "lesson.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=15:duration=24",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=24", "-c:v", "libx264", "-preset", "ultrafast",
                    "-c:a", "aac", "-shortest", str(path)], check=True)  # fmt: skip
    return path


async def _upload(client, headers, video: Path, title="Vinyasa akışı"):
    with video.open("rb") as f:
        return await client.post("/api/v1/trainer/shorts/sources", headers=headers, data={"title": title},
                                 files={"file": ("lesson.mp4", f, "video/mp4")})  # fmt: skip


async def _work(client, tmp_path):
    return await shorts_db.run_once(client._transport.app.state.storage, tmp_path)


async def test_upload_analyse_cut_and_consent(client, lesson_video, tmp_path):
    _, admin = await make_user(role=UserRole.admin)
    trainer, t_h, _ = await approved_trainer(client, admin)
    member, m_h = await make_user()
    assert (await _upload(client, m_h, lesson_video)).status_code == 403
    with_html = await client.post("/api/v1/trainer/shorts/sources", headers=t_h, data={"title": "x x"},
                                  files={"file": ("a.mp4", b"<html>not a video</html>", "video/mp4")})  # fmt: skip
    assert with_html.status_code == 422

    up = await _upload(client, t_h, lesson_video)
    assert up.status_code == 202, up.text
    src = up.json()
    assert src["status"] == "uploaded" and src["preview_url"] is None
    assert await _work(client, tmp_path) >= 1
    src = (await client.get(f"/api/v1/trainer/shorts/sources/{src['source_id']}", headers=t_h)).json()
    assert src["status"] == "ready" and 23 < src["duration_s"] < 25 and src["highlights"]
    assert all(h["end"] - h["start"] >= 10 for h in src["highlights"])
    preview = await client.get(src["preview_url"])
    assert preview.status_code == 200 and preview.headers["content-type"] == "video/mp4"
    assert (await client.get(src["preview_url"].replace("sig=", "sig=0"))).status_code == 404  # tampered link

    # a clip with a member in it: only the trainer's students can be asked
    bad = await client.post(f"/api/v1/trainer/shorts/sources/{src['source_id']}/clips", headers=t_h,
                            json={"title": "Geçiş", "start_s": 2, "end_s": 14, "member_ids": [str(member.user_id)]})  # fmt: skip
    assert bad.status_code == 422
    assert (await client.get("/api/v1/trainer/shorts/clips", headers=t_h)).json() == []  # nothing left behind
    at = (datetime.now(UTC) + timedelta(days=2)).replace(microsecond=0).isoformat()
    cls = (await client.post("/api/v1/trainer/classes", json={"title": "Akış", "branch": "yoga", "mode": "online", "starts_at": at,
                                                             "minutes": 60, "capacity": 5, "min_participants": 1, "price": 0},
                             headers=t_h)).json()  # fmt: skip
    await client.post(f"/api/v1/classes/{cls['class_id']}/enroll", headers=m_h)
    students = (await client.get("/api/v1/trainer/shorts/students", headers=t_h)).json()
    assert [s["user_id"] for s in students] == [str(member.user_id)]

    made = await client.post(f"/api/v1/trainer/shorts/sources/{src['source_id']}/clips", headers=t_h,
                             json={"title": "Geçiş", "start_s": 2, "end_s": 14, "hook": "Dizin: ayak ucuna",
                                   "caption": "Nefes al", "member_ids": [str(member.user_id)]})  # fmt: skip
    assert made.status_code == 202, made.text
    clip = made.json()
    assert clip["status"] == "queued" and clip["consents"]["pending"] == 1 and not clip["publishable"]
    await _work(client, tmp_path)
    clip = (await client.get("/api/v1/trainer/shorts/clips", headers=t_h)).json()[0]
    assert clip["status"] == "ready" and clip["video_url"] and clip["download_url"] is None
    video = await client.get(clip["video_url"])
    assert video.status_code == 200 and len(video.content) > 1000
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", "-"], input=video.content, capture_output=True, check=True)  # fmt: skip
    assert probe.stdout.decode().strip() == "1080,1920"
    no = await client.patch(f"/api/v1/trainer/shorts/clips/{clip['clip_id']}", json={"portfolio": True}, headers=t_h)
    assert no.status_code == 409  # consent missing

    # the member sees the request (and a notification), watches and approves
    notes = (await client.get("/api/v1/notifications", headers=m_h)).json()
    assert any(n["type"] == "consent" for n in notes)
    req = (await client.get("/api/v1/shorts/consents", headers=m_h)).json()[0]
    assert req["clip_title"] == "Geçiş" and req["video_url"]
    _, stranger = await make_user()
    assert (await client.post(f"/api/v1/shorts/consents/{req['consent_id']}", json={"approve": True},
                              headers=stranger)).status_code == 404  # fmt: skip
    ok = await client.post(f"/api/v1/shorts/consents/{req['consent_id']}", json={"approve": True}, headers=m_h)
    assert ok.json()["status"] == "approved"
    clip = (await client.get("/api/v1/trainer/shorts/clips", headers=t_h)).json()[0]
    assert clip["publishable"] and clip["download_url"]
    dl = await client.get(clip["download_url"])
    assert dl.status_code == 200 and "attachment" in dl.headers["content-disposition"]
    on = await client.patch(f"/api/v1/trainer/shorts/clips/{clip['clip_id']}", json={"portfolio": True}, headers=t_h)
    assert on.json()["portfolio"]
    profile = (await client.get(f"/api/v1/trainers/{trainer.user_id}", headers=m_h)).json()
    assert [s["title"] for s in profile["shorts"]] == ["Geçiş"]

    # withdrawing consent takes it off the portfolio
    await client.post(f"/api/v1/shorts/consents/{req['consent_id']}", json={"approve": False}, headers=m_h)
    assert (await client.get(f"/api/v1/trainers/{trainer.user_id}", headers=m_h)).json()["shorts"] == []
    clip = (await client.get("/api/v1/trainer/shorts/clips", headers=t_h)).json()[0]
    assert not clip["portfolio"] and not clip["publishable"]

    # another trainer cannot touch it
    _, other_h, _ = await approved_trainer(client, admin)
    assert (await client.get(f"/api/v1/trainer/shorts/sources/{src['source_id']}", headers=other_h)).status_code == 404
    assert (await client.delete(f"/api/v1/trainer/shorts/clips/{clip['clip_id']}", headers=other_h)).status_code == 404


async def test_solo_clip_bounds_and_raw_retention(client, lesson_video, tmp_path):
    _, admin = await make_user(role=UserRole.admin)
    _, t_h, _ = await approved_trainer(client, admin)
    src = (await _upload(client, t_h, lesson_video)).json()
    early = await client.post(f"/api/v1/trainer/shorts/sources/{src['source_id']}/clips", headers=t_h,
                              json={"title": "Erken", "start_s": 0, "end_s": 12, "solo": True})  # fmt: skip
    assert early.status_code == 409  # not analysed yet
    await _work(client, tmp_path)
    base = f"/api/v1/trainer/shorts/sources/{src['source_id']}/clips"
    assert (
        await client.post(base, headers=t_h, json={"title": "Uzun", "start_s": 0, "end_s": 80, "solo": True})
    ).status_code == 422
    assert (
        await client.post(base, headers=t_h, json={"title": "Taşan", "start_s": 15, "end_s": 40, "solo": True})
    ).status_code == 422
    assert (await client.post(base, headers=t_h, json={"title": "Kimse", "start_s": 0, "end_s": 12})).status_code == 422
    solo = (await client.post(base, headers=t_h, json={"title": "Tek", "start_s": 0, "end_s": 12, "solo": True,
                                                       "style": "none", "audio": "muted"})).json()  # fmt: skip
    await _work(client, tmp_path)
    clip = next(
        c
        for c in (await client.get("/api/v1/trainer/shorts/clips", headers=t_h)).json()
        if c["clip_id"] == solo["clip_id"]
    )
    assert clip["status"] == "ready" and clip["publishable"] and clip["download_url"]

    # 30 days later the raw video goes; the clip stays
    async with SessionLocal() as db:
        await db.execute(update(ShortsSource).where(ShortsSource.source_id == src["source_id"])
                         .values(raw_expires_at=datetime.now(UTC) - timedelta(minutes=1)))  # fmt: skip
        await db.commit()
    done = await housekeeping.run_once(client._transport.app.state.storage)
    assert done["shorts_raw_videos"] >= 1
    gone = (await client.get(f"/api/v1/trainer/shorts/sources/{src['source_id']}", headers=t_h)).json()
    assert gone["status"] == "expired" and gone["preview_url"] is None and gone["highlights"] == []
    assert (await client.get(clip["video_url"])).status_code == 200
    assert (await client.delete(f"/api/v1/trainer/shorts/sources/{src['source_id']}", headers=t_h)).status_code == 204
