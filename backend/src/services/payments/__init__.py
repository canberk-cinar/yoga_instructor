"""Payment port: a hosted checkout, reading its result, refunds. Implementations: `fake` (dev/test)
and `iyzico` (Checkout Form). Routes depend on the port only; amounts are kuruş (int)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal, Protocol


@dataclass(frozen=True)
class Buyer:
    user_id: str
    name: str
    surname: str
    email: str
    ip: str
    city: str = "İstanbul"


@dataclass(frozen=True)
class CheckoutRequest:
    order_id: str
    amount: int  # kuruş
    description: str
    item_id: str
    buyer: Buyer
    callback_url: str
    category: str = "Ders"


@dataclass(frozen=True)
class Checkout:
    token: str
    page_url: str


@dataclass(frozen=True)
class PaymentResult:
    status: Literal["paid", "failed", "pending"]
    payment_id: str | None = None
    item_id: str | None = None  # the transaction id refunds go against
    paid_amount: int | None = None
    failure: str | None = None
    raw: dict = field(default_factory=dict)


@dataclass(frozen=True)
class RefundResult:
    ok: bool
    ref: str | None = None
    failure: str | None = None


class PaymentProvider(Protocol):
    name: str

    async def create_checkout(self, req: CheckoutRequest) -> Checkout: ...
    async def retrieve(self, token: str) -> PaymentResult: ...
    async def refund(self, item_id: str, amount: int, ip: str) -> RefundResult: ...


class PaymentError(RuntimeError):
    """The provider refused or could not be reached."""


# --- refund policy (pure) ------------------------------------------------------------------------

FULL_REFUND_BEFORE = timedelta(hours=24)


def refund_amount(paid: int, starts_at: datetime, now: datetime, by: Literal["member", "trainer", "system"]) -> int:
    """Trainer or system cancellations refund everything; a member gets everything back until 24 hours
    before the start, half after that, nothing once it started."""
    if by != "member":
        return paid
    if now >= starts_at:
        return 0
    if starts_at - now >= FULL_REFUND_BEFORE:
        return paid
    return paid // 2


def kurus(try_amount: int) -> int:
    return try_amount * 100


def money(amount: int) -> str:
    """kuruş → "650.00" (the providers' decimal string)."""
    return f"{amount // 100}.{amount % 100:02d}"


def build_provider(settings: Any) -> PaymentProvider:
    """The configured provider; the fake one is never allowed in production."""
    if settings.payment_provider == "iyzico":
        from src.services.payments.iyzico import IyzicoProvider

        if not settings.iyzico_api_key or settings.iyzico_secret_key is None:
            raise RuntimeError("YOGA_IYZICO_API_KEY / YOGA_IYZICO_SECRET_KEY are required for iyzico")
        return IyzicoProvider(settings.iyzico_base_url, settings.iyzico_api_key,
                              settings.iyzico_secret_key.get_secret_value())  # fmt: skip
    if settings.env == "prod":
        raise RuntimeError("The fake payment provider is not allowed in production")
    from src.services.payments.fake import FakeProvider

    return FakeProvider(settings.app_base_url)
