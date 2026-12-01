import uuid
from datetime import UTC, datetime, timedelta

import jwt as pyjwt

from src.auth.jwt import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    hash_password,
    verify_password,
)
from src.config import get_settings


def test_password_hash_roundtrip_and_72_byte_limit():
    h = hash_password("correct horse battery")
    assert verify_password("correct horse battery", h) and not verify_password("wrong", h)
    long = "x" * 100
    assert verify_password("x" * 72 + "different tail", hash_password(long))  # bcrypt only sees 72 bytes


def test_token_types_are_not_interchangeable():
    uid, jti = uuid.uuid4(), uuid.uuid4()
    access = create_access_token(uid)
    refresh = create_refresh_token(uid, jti, datetime.now(UTC) + timedelta(days=1))
    assert decode_access_token(access) == uid and decode_refresh_token(refresh) == (uid, jti)
    assert decode_access_token(refresh) is None and decode_refresh_token(access) is None


def test_expired_and_tampered_tokens_are_rejected():
    s = get_settings()
    uid = uuid.uuid4()
    expired = pyjwt.encode(
        {
            "sub": str(uid),
            "type": "access",
            "iat": datetime.now(UTC) - timedelta(hours=2),
            "exp": datetime.now(UTC) - timedelta(hours=1),
        },
        s.jwt_secret_key.get_secret_value(),
        algorithm=s.jwt_algorithm,
    )
    assert decode_access_token(expired) is None
    forged = pyjwt.encode(
        {"sub": str(uid), "type": "access", "iat": datetime.now(UTC), "exp": datetime.now(UTC) + timedelta(hours=1)},
        "another-secret-that-is-long-enough-for-hs256",
        algorithm="HS256",
    )
    assert decode_access_token(forged) is None
    none_alg = pyjwt.encode({"sub": str(uid), "type": "access"}, key=None, algorithm="none")
    assert decode_access_token(none_alg) is None
