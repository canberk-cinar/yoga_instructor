"""A simulated provider for development and tests: the "card page" is a screen in our own web app
that reports success or failure. Refused in production (see build_provider)."""

from __future__ import annotations

import secrets

from src.services.payments import Checkout, CheckoutRequest, PaymentResult, RefundResult, SubMerchantRequest


class FakeProvider:
    name = "fake"

    def __init__(self, app_base_url: str) -> None:
        self.app_base_url = app_base_url.rstrip("/")
        self.outcomes: dict[str, bool] = {}  # token → paid?
        self.amounts: dict[str, int] = {}
        self.refunds: list[tuple[str, int]] = []
        self.fail_refunds = False
        self.splits: dict[str, tuple[str | None, int | None]] = {}  # token → (sub-merchant, share)
        self.submerchants: list[SubMerchantRequest] = []
        self.approved: list[str] = []
        self.fail_approvals = False

    async def create_checkout(self, req: CheckoutRequest) -> Checkout:
        token = "fake_" + secrets.token_urlsafe(18)
        self.amounts[token] = req.amount
        self.splits[token] = (req.submerchant_key, req.submerchant_price)
        return Checkout(token=token, page_url=f"{self.app_base_url}/pay/fake/{token}")

    def complete(self, token: str, success: bool) -> None:
        if token not in self.amounts:
            raise KeyError(token)
        self.outcomes[token] = success

    async def retrieve(self, token: str) -> PaymentResult:
        if token not in self.outcomes:
            return PaymentResult(status="pending")
        if not self.outcomes[token]:
            return PaymentResult(status="failed", failure="Kart reddedildi (test)")
        return PaymentResult(status="paid", payment_id=f"pay_{token[-8:]}", item_id=f"itm_{token[-8:]}",
                             paid_amount=self.amounts[token])  # fmt: skip

    async def refund(self, item_id: str, amount: int, ip: str) -> RefundResult:
        if self.fail_refunds:
            return RefundResult(ok=False, failure="refund refused (test)")
        self.refunds.append((item_id, amount))
        return RefundResult(ok=True, ref=f"ref_{len(self.refunds)}")

    async def create_submerchant(self, req: SubMerchantRequest) -> str:
        self.submerchants.append(req)
        return "sm_" + secrets.token_hex(8)

    async def approve(self, item_id: str) -> bool:
        if self.fail_approvals:
            return False
        self.approved.append(item_id)
        return True
