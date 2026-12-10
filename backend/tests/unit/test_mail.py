import json

import pytest

from src.config import Settings
from src.services.mail import (
    ConsoleMailer,
    FileMailer,
    SmtpMailer,
    build_mailer,
    reset_password_mail,
    verify_email_mail,
)


def _settings(**kw):
    return Settings(jwt_secret_key="x" * 32, **kw)


def test_backend_choice_and_prod_guard(tmp_path):
    assert isinstance(build_mailer(_settings(env="dev", mail_backend="console")), ConsoleMailer)
    assert isinstance(build_mailer(_settings(env="dev", mail_backend="file", mail_dir=tmp_path)), FileMailer)
    assert isinstance(build_mailer(_settings(env="prod", mail_backend="smtp", smtp_host="smtp.example")), SmtpMailer)
    for backend in ("console", "file"):
        with pytest.raises(ValueError):
            build_mailer(_settings(env="prod", mail_backend=backend))


async def test_file_mailer_writes_one_json_per_message(tmp_path):
    mailer = FileMailer(tmp_path / "mail")
    await mailer.send(verify_email_mail("a@b.co", "123456", 15))
    files = list((tmp_path / "mail").glob("*.json"))
    assert len(files) == 1 and json.loads(files[0].read_text())["to"] == "a@b.co"


def test_messages_carry_the_secret_and_lifetime_in_both_languages():
    m = verify_email_mail("a@b.co", "654321", 15)
    assert m.body.count("654321") == 2 and "15 dakika" in m.body and "15 minutes" in m.body
    r = reset_password_mail("a@b.co", "http://app/reset-password?token=abc", 30)
    assert r.body.count("token=abc") == 2
