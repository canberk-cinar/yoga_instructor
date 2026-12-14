"""Push notifications behind one small port.

    off     nothing is sent (default)
    log     dev: the message is logged
    memory  tests: messages are kept in `outbox`
    expo    Expo's push service, which hands over to Apple (APNs) and Google (FCM)

The text leaves our system through those companies and shows on a lock screen: it never carries health
details or the content of a private message.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from src.config import Settings

log = logging.getLogger(__name__)

EXPO_URL = "https://exp.host/--/api/v2/push/send"
BATCH = 100  # Expo's limit per request


@dataclass(frozen=True, slots=True)
class Push:
    token: str
    title: str
    body: str
    link: str | None = None  # app route opened on tap


class PushSender(Protocol):
    async def send(self, messages: list[Push]) -> list[str]:
        """Returns the tokens that no longer exist, so the caller can forget them."""
        ...


class LogPushSender:
    async def send(self, messages: list[Push]) -> list[str]:
        for m in messages:
            log.info("DEV PUSH title=%s link=%s", m.title, m.link)
        return []


@dataclass
class MemoryPushSender:
    outbox: list[Push] = field(default_factory=list)
    gone: set[str] = field(default_factory=set)

    async def send(self, messages: list[Push]) -> list[str]:
        self.outbox.extend(messages)
        return [m.token for m in messages if m.token in self.gone]


@dataclass
class ExpoPushSender:
    access_token: str | None = None
    transport: httpx.AsyncBaseTransport | None = None  # tests

    async def send(self, messages: list[Push]) -> list[str]:
        headers = {"Authorization": f"Bearer {self.access_token}"} if self.access_token else {}
        gone: list[str] = []
        async with httpx.AsyncClient(timeout=10, transport=self.transport) as client:
            for start in range(0, len(messages), BATCH):
                batch = messages[start : start + BATCH]
                payload = [
                    {"to": m.token, "title": m.title, "body": m.body, "sound": "default",
                     "data": {"link": m.link} if m.link else {}}
                    for m in batch
                ]  # fmt: skip
                try:
                    res = await client.post(EXPO_URL, json=payload, headers=headers)
                    res.raise_for_status()
                    tickets = res.json().get("data", [])
                except httpx.HTTPError, ValueError:
                    # The notification stays in the app's inbox; a lost push is not retried.
                    log.warning("Push batch of %d could not be sent", len(batch), exc_info=True)
                    continue
                for m, ticket in zip(batch, tickets, strict=False):
                    if ticket.get("status") == "error":
                        error = (ticket.get("details") or {}).get("error")
                        if error == "DeviceNotRegistered":
                            gone.append(m.token)
                        else:
                            log.warning("Push refused: %s", error or ticket.get("message"))
        return gone


def build_push_sender(settings: Settings) -> PushSender | None:
    if settings.push_backend == "log":
        if settings.env == "prod":
            raise ValueError("YOGA_PUSH_BACKEND=log is a development backend")
        return LogPushSender()
    if settings.push_backend == "expo":
        token = settings.expo_access_token
        return ExpoPushSender(token.get_secret_value() if token else None)
    return None
