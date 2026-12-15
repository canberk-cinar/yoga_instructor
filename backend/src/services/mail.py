"""Outgoing e-mail behind one small port, so routes never know how mail leaves the system.

    console  dev: the message is logged (codes included) and nothing is sent
    smtp     production: stdlib smtplib in a worker thread (STARTTLS by default)
    memory   tests: messages are kept in `outbox`
    file     dev / browser tests: one JSON file per message in `mail_dir` (never in prod)

Message text is built here too (Turkish first, English second): one place to review the copy.
"""

from __future__ import annotations

import json
import logging
import smtplib
import time
import uuid
from dataclasses import asdict, dataclass, field
from email.message import EmailMessage
from pathlib import Path
from typing import Protocol

import anyio.to_thread

from src.config import Settings

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Mail:
    to: str
    subject: str
    body: str


class Mailer(Protocol):
    async def send(self, mail: Mail) -> None: ...


class ConsoleMailer:
    """Development only: prints the message (it contains one-time codes) to the log."""

    async def send(self, mail: Mail) -> None:
        log.info("DEV MAIL to=%s subject=%s\n%s", mail.to, mail.subject, mail.body)


@dataclass
class MemoryMailer:
    outbox: list[Mail] = field(default_factory=list)

    async def send(self, mail: Mail) -> None:
        self.outbox.append(mail)


@dataclass
class FileMailer:
    """Writes each message to <dir>/<time>-<id>.json so end-to-end tests can read codes and links."""

    directory: Path

    async def send(self, mail: Mail) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{time.time_ns()}-{uuid.uuid4().hex[:8]}.json"
        path.write_text(json.dumps(asdict(mail), ensure_ascii=False), encoding="utf-8")


@dataclass
class SmtpMailer:
    host: str
    port: int
    username: str
    password: str
    sender: str
    starttls: bool = True

    def _send_sync(self, mail: Mail) -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, mail.to, mail.subject
        msg.set_content(mail.body)
        with smtplib.SMTP(self.host, self.port, timeout=15) as smtp:
            if self.starttls:
                smtp.starttls()
            if self.username:
                smtp.login(self.username, self.password)
            smtp.send_message(msg)

    async def send(self, mail: Mail) -> None:
        await anyio.to_thread.run_sync(self._send_sync, mail)


def build_mailer(settings: Settings) -> Mailer:
    if settings.mail_backend == "smtp":
        return SmtpMailer(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password.get_secret_value() if settings.smtp_password else "",
            sender=settings.mail_from,
            starttls=settings.smtp_starttls,
        )
    if settings.mail_backend == "memory":
        return MemoryMailer()
    if settings.env == "prod":
        raise ValueError(f"YOGA_MAIL_BACKEND={settings.mail_backend} is not allowed in prod: it exposes one-time codes")
    if settings.mail_backend == "file":
        return FileMailer(settings.mail_dir)
    return ConsoleMailer()


# --- messages -----------------------------------------------------------------------------------


def verify_email_mail(to: str, code: str, minutes: int) -> Mail:
    return Mail(
        to=to,
        subject="Forma doğrulama kodun / your Forma verification code",
        body=(
            f"Doğrulama kodun: {code}\n"
            f"Kod {minutes} dakika geçerli. Bu isteği sen yapmadıysan bu e-postayı yok sayabilirsin.\n\n"
            f"Your verification code: {code}\n"
            f"It is valid for {minutes} minutes. If you did not ask for it, ignore this e-mail.\n"
        ),
    )


def reset_password_mail(to: str, link: str, minutes: int) -> Mail:
    return Mail(
        to=to,
        subject="Forma şifre sıfırlama / reset your Forma password",
        body=(
            f"Şifreni sıfırlamak için bağlantıyı aç ({minutes} dakika geçerli):\n{link}\n"
            "Bu isteği sen yapmadıysan şifren değişmedi; bu e-postayı yok sayabilirsin.\n\n"
            f"Open the link to reset your password (valid for {minutes} minutes):\n{link}\n"
            "If you did not ask for this, your password has not changed.\n"
        ),
    )


def account_archived_mail(to: str, days: int, purge_on: str) -> Mail:
    return Mail(
        to=to,
        subject="Forma hesabın silinmek üzere / your Forma account is scheduled for deletion",
        body=(
            f"Hesabın silinmek üzere arşive alındı. {purge_on} tarihine kadar ({days} gün) e-postan ve şifrenle "
            "giriş yaparsan hesabın geri gelir; sonrasında tüm verilerin kalıcı olarak silinir.\n"
            "Bu işlemi sen yapmadıysan hemen giriş yap ve şifreni değiştir.\n\n"
            f"Your account is archived. Sign in with your e-mail and password before {purge_on} ({days} days) "
            "to restore it; after that all your data is erased for good.\n"
            "If this was not you, sign in now and change your password.\n"
        ),
    )
