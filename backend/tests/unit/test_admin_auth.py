import pytest
from fastapi import HTTPException
from pydantic import SecretStr

from src.auth.dependencies import require_admin


class _S:
    admin_token = SecretStr("secret")


async def test_admin_token_accepted():
    await require_admin(_S(), x_admin_token="secret")


@pytest.mark.parametrize("token", [None, "", "wrong"])
async def test_admin_token_rejected(token):
    with pytest.raises(HTTPException) as e:
        await require_admin(_S(), x_admin_token=token)
    assert e.value.status_code == 401
