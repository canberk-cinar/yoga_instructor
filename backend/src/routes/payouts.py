"""Trainer payout account (sub-merchant at the payment provider) and earnings (W8b)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter

from src.auth.dependencies import CurrentUser
from src.database.db_services import billing as billing_db
from src.database.db_services import earnings as earnings_db
from src.database.db_services import trainer as trainer_db
from src.database.models import PayoutAccount
from src.routes.deps import DbDep, PaymentsDep, rate_limit
from src.schemas.payout import EarningOut, EarningsOut, PayoutAccountIn, PayoutAccountOut
from src.services import crypto
from src.services.payments import PaymentError, SubMerchantRequest, valid_iban
from src.services.trainers import valid_national_id
from src.shared.errors import ForbiddenError, InvalidRequestError, ServiceUnavailableError
from src.shared.plans import PLANS

router = APIRouter(prefix="/api/v1/trainer", tags=["payouts"])


async def commission_pct(db, trainer_id: uuid.UUID) -> int:
    """From the trainer's plan: Standard 15 %, Pro 8 %."""
    sub = await billing_db.current(db, trainer_id, "trainer")
    return int(PLANS[sub.plan if sub else "standard"]["commission_pct"])


def _out(a: PayoutAccount, pct: int) -> PayoutAccountOut:
    return PayoutAccountOut(kind=a.kind, legal_name=a.legal_name, iban_masked=f"TR•• •••• •••• •••• •••• {a.iban_last4}",
                            tax_office=a.tax_office, address=a.address, city=a.city, commission_pct=pct,
                            updated_at=a.updated_at)  # fmt: skip


async def _trainer(db, user_id: uuid.UUID):
    prof = await trainer_db.profile(db, user_id)
    if prof is None:
        raise ForbiddenError("Only trainers have a payout account")
    return prof


@router.put("/payout-account", response_model=PayoutAccountOut, dependencies=[rate_limit("payout", "10/hour")])
async def set_payout_account(
    user: CurrentUser, db: DbDep, provider: PaymentsDep, req: PayoutAccountIn
) -> PayoutAccountOut:
    """Registers the trainer as a sub-merchant at the provider (lesson payments are split to it).
    The IBAN and identity number are stored encrypted; responses show the last four IBAN digits only."""
    await _trainer(db, user.user_id)
    iban = req.iban.replace(" ", "").upper()
    if not valid_iban(iban):
        raise InvalidRequestError("The IBAN is not a valid Turkish IBAN")
    if req.kind in ("personal", "private_company") and not (
        req.identity_number and valid_national_id(req.identity_number)
    ):
        raise InvalidRequestError("A valid national ID number is required")
    if req.kind != "personal" and not req.tax_office:
        raise InvalidRequestError("The tax office is required for companies")
    if req.kind == "limited_company" and not (
        req.tax_number and req.tax_number.isdigit() and len(req.tax_number) == 10
    ):
        raise InvalidRequestError("A 10-digit tax number is required")
    names = req.legal_name.split()
    sm = SubMerchantRequest(
        external_id=str(user.user_id), kind=req.kind, legal_name=req.legal_name.strip(), contact_name=names[0],
        contact_surname=" ".join(names[1:]) or "-", email=user.email, iban=iban, address=req.address.strip(),
        city=req.city.strip(), identity_number=req.identity_number, tax_office=req.tax_office, tax_number=req.tax_number,
    )  # fmt: skip
    try:
        key = await provider.create_submerchant(sm)
    except PaymentError as exc:
        raise ServiceUnavailableError(str(exc)) from exc
    row = await earnings_db.save_account(
        db, user.user_id, kind=req.kind, legal_name=sm.legal_name, iban_enc=crypto.encrypt(iban.encode()),
        iban_last4=iban[-4:], identity_enc=crypto.encrypt(req.identity_number.encode()) if req.identity_number else None,
        tax_office=req.tax_office, tax_number=req.tax_number, address=sm.address, city=sm.city, provider=provider.name,
        provider_key=key,
    )  # fmt: skip
    return _out(row, await commission_pct(db, user.user_id))


@router.get("/earnings", response_model=EarningsOut)
async def earnings(user: CurrentUser, db: DbDep) -> EarningsOut:
    await _trainer(db, user.user_id)
    pct = await commission_pct(db, user.user_id)
    acc = await earnings_db.account(db, user.user_id)
    items = await earnings_db.ledger(db, user.user_id)
    month = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    live = [e for e in items if e.status != "reversed"]
    return EarningsOut(
        account=_out(acc, pct) if acc else None, commission_pct=pct,
        pending=sum(e.net - e.reversed for e in live if e.released_at is None),
        released=sum(e.net - e.reversed for e in live if e.released_at is not None),
        month_net=sum(e.net - e.reversed for e in live if e.lesson_at >= month),
        items=[EarningOut.model_validate(e, from_attributes=True) for e in items],
    )  # fmt: skip
