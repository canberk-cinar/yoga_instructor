"""LiveKit room access tokens (a JWT signed with the API secret; no SDK needed).

The token lets one identity join one room for a short time; LiveKit checks it when the browser connects.
Spec: https://docs.livekit.io/home/get-started/authentication/"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt


@dataclass(frozen=True)
class RoomGrant:
    room: str
    identity: str
    name: str
    can_publish: bool = True
    room_admin: bool = False


def room_token(api_key: str, api_secret: str, grant: RoomGrant, ttl: timedelta, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    claims = {
        "iss": api_key,
        "sub": grant.identity,
        "name": grant.name,
        "nbf": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
        "video": {
            "room": grant.room,
            "roomJoin": True,
            "canPublish": grant.can_publish,
            "canSubscribe": True,
            "canPublishData": True,
            "roomAdmin": grant.room_admin,
        },
    }
    return jwt.encode(claims, api_secret, algorithm="HS256")


def lesson_window(starts_at: datetime, minutes: int) -> tuple[datetime, datetime]:
    """Rooms open 15 minutes before the start and close 15 minutes after the end."""
    return starts_at - timedelta(minutes=15), starts_at + timedelta(minutes=minutes + 15)
