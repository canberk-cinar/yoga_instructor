"""Push notifications: phones register per login, the job sends what the user wants to receive, and a
signed-out phone stays silent."""

import uuid

import httpx
import pytest

from src import push_dispatch
from src.services.push import ExpoPushSender, MemoryPushSender, Push
from tests.integration.test_trainers import approved_trainer

PASSWORD = "Parola-12345!"


@pytest.fixture(autouse=True)
async def _empty_queue(client):
    """Notifications of other tests are waiting too: handle them before each test."""
    await push_dispatch.run_once(MemoryPushSender())


async def signed_in(client) -> tuple[dict[str, str], str]:
    """A real login (the access token names its session); returns headers and the refresh token."""
    email = f"{uuid.uuid4().hex[:12]}@example.com"
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "display_name": "Deniz", "accept_terms": True},
    )
    assert res.status_code == 201, res.text
    pair = res.json()
    return {"Authorization": f"Bearer {pair['access_token']}"}, pair["refresh_token"]


def phone() -> str:
    return f"ExponentPushToken[{uuid.uuid4().hex[:22]}]"


async def register(client, headers, token):
    res = await client.post(
        "/api/v1/notifications/devices", json={"token": token, "platform": "android"}, headers=headers
    )
    assert res.status_code == 204, res.text


async def program(client, headers):
    await client.patch("/api/v1/me/profile", json={"coach": "atlas", "days_per_week": 3}, headers=headers)
    assert (await client.post("/api/v1/program", headers=headers)).status_code == 201


async def run(sender=None, token=None) -> list[Push]:
    sender = sender or MemoryPushSender()
    await push_dispatch.run_once(sender)
    return [m for m in sender.outbox if token is None or m.token == token]


async def test_a_new_notification_reaches_the_phone_once(client):
    headers, _ = await signed_in(client)
    token = phone()
    await register(client, headers, token)
    await program(client, headers)
    sent = await run(token=token)
    assert [(m.title, m.link) for m in sent] == [("Atlas programını yazdı", "/program")]
    assert await run(token=token) == []  # not twice


async def test_the_settings_switch_and_sign_out_silence_the_phone(client):
    headers, refresh = await signed_in(client)
    token = phone()
    await register(client, headers, token)
    await client.patch("/api/v1/me/profile", json={"notifications": {"coach|push": False}}, headers=headers)
    await program(client, headers)
    assert await run(token=token) == []
    assert (await client.get("/api/v1/notifications", headers=headers)).json()  # still in the app

    await client.patch("/api/v1/me/profile", json={"notifications": {"coach|push": True}}, headers=headers)
    await client.post("/api/v1/auth/logout", json={"refresh_token": refresh})
    await client.post("/api/v1/subscription/trial", json={"plan": "premium"}, headers=headers)
    assert await run(token=token) == []


async def test_a_phone_belongs_to_the_last_account_that_registered_it(client):
    first, _ = await signed_in(client)
    second, _ = await signed_in(client)
    token = phone()
    await register(client, first, token)
    await register(client, second, token)
    await program(client, first)
    assert await run(token=token) == []
    await program(client, second)
    assert len(await run(token=token)) == 1
    # only the owner can remove it
    await client.post("/api/v1/notifications/devices/remove", json={"token": token}, headers=first)
    export = (await client.get("/api/v1/me/export", headers=second)).json()
    assert [d["platform"] for d in export["push_devices"]] == ["android"]
    await client.post("/api/v1/notifications/devices/remove", json={"token": token}, headers=second)
    export = (await client.get("/api/v1/me/export", headers=second)).json()
    assert export["push_devices"] == []


async def test_bad_tokens_are_refused_and_dead_ones_forgotten(client):
    headers, _ = await signed_in(client)
    bad = await client.post("/api/v1/notifications/devices", json={"token": "abc", "platform": "ios"}, headers=headers)
    assert bad.status_code == 422
    token = phone()
    await register(client, headers, token)
    await program(client, headers)
    await run(MemoryPushSender(gone={token}))
    export = (await client.get("/api/v1/me/export", headers=headers)).json()
    assert export["push_devices"] == []


async def test_a_message_rings_once_without_its_text(client, admin):
    trainer, trainer_headers, _ = await approved_trainer(client, admin)
    member, _ = await signed_in(client)
    conv = (
        await client.post("/api/v1/conversations", json={"trainer_id": str(trainer.user_id)}, headers=member)
    ).json()["conversation_id"]
    token = phone()
    await register(client, member, token)
    outbox = MemoryPushSender()
    client._transport.app.state.push = outbox
    try:
        for text in ("Dizim ağrıyor mu?", "İkinci mesaj"):
            res = await client.post(
                f"/api/v1/conversations/{conv}/messages", json={"body": text}, headers=trainer_headers
            )
            assert res.status_code == 201
    finally:
        client._transport.app.state.push = None
    sent = [m for m in outbox.outbox if m.token == token]
    assert [(m.title, m.body, m.link) for m in sent] == [
        ("Yeni mesajın var", "Okumak için Forma'yı aç.", f"/messages/{conv}")
    ]


async def test_expo_sender_batches_and_reports_dead_tokens():
    seen: list[list[dict]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        import json

        batch = json.loads(request.content)
        seen.append(batch)
        assert request.headers["authorization"] == "Bearer secret"
        tickets = [
            {"status": "error", "details": {"error": "DeviceNotRegistered"}} if m["to"] == "t0" else {"status": "ok"}
            for m in batch
        ]
        return httpx.Response(200, json={"data": tickets})

    sender = ExpoPushSender("secret", transport=httpx.MockTransport(answer))
    gone = await sender.send([Push(f"t{i}", "a", "b", "/program") for i in range(101)])
    assert gone == ["t0"]
    assert [len(b) for b in seen] == [100, 1]
    assert seen[0][1]["data"] == {"link": "/program"}


async def test_expo_outage_does_not_raise():
    sender = ExpoPushSender(transport=httpx.MockTransport(lambda _: httpx.Response(503)))
    assert await sender.send([Push("t", "a", "b")]) == []
