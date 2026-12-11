"""iyzico Checkout Form adapter (hosted card page; card data never reaches us).

Auth: IYZWSv2 — HMAC-SHA256(secret, randomKey + uriPath + body) in hex, sent base64-encoded as
"apiKey:…&randomKey:…&signature:…". Endpoints:
  POST /payment/iyzipos/checkoutform/initialize/auth/ecom   → token, paymentPageUrl
  POST /payment/iyzipos/checkoutform/auth/ecom/detail       → paymentStatus, paymentId, itemTransactions
  POST /payment/refund                                      → refund one item transaction
Not yet exercised against the iyzico sandbox (no account at the time of writing)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

import httpx

from src.services.payments import (
    Checkout,
    CheckoutRequest,
    PaymentError,
    PaymentResult,
    RefundResult,
    SubMerchantRequest,
    money,
)

INIT = "/payment/iyzipos/checkoutform/initialize/auth/ecom"
DETAIL = "/payment/iyzipos/checkoutform/auth/ecom/detail"
REFUND = "/payment/refund"
SUBMERCHANT = "/onboarding/submerchant"
APPROVE = "/payment/iyzipos/item/approve"
SUBMERCHANT_TYPES = {"personal": "PERSONAL", "private_company": "PRIVATE_COMPANY",
                     "limited_company": "LIMITED_OR_JOINT_STOCK_COMPANY"}  # fmt: skip
# iyzico requires an identity number for the buyer; this placeholder is the documented test value.
# Real identity numbers are not collected for card payments (KVKK: data minimisation).
PLACEHOLDER_IDENTITY = "11111111111"


def auth_headers(api_key: str, secret: str, path: str, body: str, random_key: str | None = None) -> dict[str, str]:
    rnd = random_key or f"{int(time.time() * 1000)}{secrets.randbelow(10**9)}"
    signature = hmac.new(secret.encode(), (rnd + path + body).encode(), hashlib.sha256).hexdigest()
    token = base64.b64encode(f"apiKey:{api_key}&randomKey:{rnd}&signature:{signature}".encode()).decode()
    return {"Authorization": f"IYZWSv2 {token}", "x-iyzi-rnd": rnd, "Content-Type": "application/json"}


def init_body(req: CheckoutRequest) -> dict[str, Any]:
    price = money(req.amount)
    address = {"contactName": f"{req.buyer.name} {req.buyer.surname}", "city": req.buyer.city, "country": "Turkey",
               "address": req.buyer.city}  # fmt: skip
    return {
        "locale": "tr",
        "conversationId": req.order_id,
        "price": price,
        "paidPrice": price,
        "currency": "TRY",
        "basketId": req.order_id,
        "paymentGroup": "PRODUCT",
        "callbackUrl": req.callback_url,
        "enabledInstallments": [1],
        "buyer": {
            "id": req.buyer.user_id,
            "name": req.buyer.name,
            "surname": req.buyer.surname,
            "email": req.buyer.email,
            "identityNumber": PLACEHOLDER_IDENTITY,
            "registrationAddress": req.buyer.city,
            "city": req.buyer.city,
            "country": "Turkey",
            "ip": req.buyer.ip,
        },
        "billingAddress": address,
        "basketItems": [_item(req, price)],
    }


def _item(req: CheckoutRequest, price: str) -> dict[str, Any]:
    item = {"id": req.item_id, "name": req.description[:100], "category1": req.category, "itemType": "VIRTUAL",
            "price": price}  # fmt: skip
    if req.submerchant_key and req.submerchant_price is not None:
        item |= {"subMerchantKey": req.submerchant_key, "subMerchantPrice": money(req.submerchant_price)}
    return item


def submerchant_body(req: SubMerchantRequest) -> dict[str, Any]:
    body: dict[str, Any] = {
        "locale": "tr", "conversationId": req.external_id, "subMerchantExternalId": req.external_id,
        "subMerchantType": SUBMERCHANT_TYPES[req.kind], "address": req.address, "email": req.email,
        "name": req.legal_name, "iban": req.iban, "currency": "TRY", "contactName": req.contact_name,
        "contactSurname": req.contact_surname,
    }  # fmt: skip
    if req.identity_number:
        body["identityNumber"] = req.identity_number
    if req.kind != "personal":
        body |= {"taxOffice": req.tax_office, "legalCompanyTitle": req.legal_name}
    if req.kind == "limited_company":
        body["taxNumber"] = req.tax_number
    return body


def parse_detail(data: dict[str, Any]) -> PaymentResult:
    if data.get("status") != "success":
        return PaymentResult(status="failed", failure=str(data.get("errorMessage") or "error")[:200], raw=data)
    state = data.get("paymentStatus")
    if state != "SUCCESS":
        return PaymentResult(status="failed" if state == "FAILURE" else "pending",
                             failure=str(data.get("errorMessage") or state)[:200], raw=data)  # fmt: skip
    items = data.get("itemTransactions") or [{}]
    paid = round(float(data.get("paidPrice", 0)) * 100)
    return PaymentResult(status="paid", payment_id=str(data.get("paymentId")),
                         item_id=str(items[0].get("paymentTransactionId")), paid_amount=paid, raw=data)  # fmt: skip


class IyzicoProvider:
    name = "iyzico"

    def __init__(self, base_url: str, api_key: str, secret: str, client: httpx.AsyncClient | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key, self.secret = api_key, secret
        self.client = client or httpx.AsyncClient(timeout=30)

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        try:
            r = await self.client.post(self.base_url + path, content=body.encode(),
                                       headers=auth_headers(self.api_key, self.secret, path, body))  # fmt: skip
        except httpx.HTTPError as exc:
            raise PaymentError("Payment provider unreachable") from exc
        try:
            return r.json()
        except ValueError:
            raise PaymentError(f"Payment provider answered HTTP {r.status_code}") from None

    async def create_checkout(self, req: CheckoutRequest) -> Checkout:
        data = await self._post(INIT, init_body(req))
        if data.get("status") != "success" or not data.get("token"):
            raise PaymentError(str(data.get("errorMessage") or "Checkout could not be started"))
        return Checkout(token=data["token"], page_url=data["paymentPageUrl"])

    async def retrieve(self, token: str) -> PaymentResult:
        return parse_detail(await self._post(DETAIL, {"locale": "tr", "token": token}))

    async def refund(self, item_id: str, amount: int, ip: str) -> RefundResult:
        data = await self._post(REFUND, {"locale": "tr", "paymentTransactionId": item_id, "price": money(amount),
                                         "currency": "TRY", "ip": ip})  # fmt: skip
        if data.get("status") != "success":
            return RefundResult(ok=False, failure=str(data.get("errorMessage") or "refund failed")[:200])
        return RefundResult(ok=True, ref=str(data.get("paymentId") or data.get("paymentTransactionId")))

    async def create_submerchant(self, req: SubMerchantRequest) -> str:
        data = await self._post(SUBMERCHANT, submerchant_body(req))
        if data.get("status") != "success" or not data.get("subMerchantKey"):
            raise PaymentError(str(data.get("errorMessage") or "Payout account could not be created"))
        return str(data["subMerchantKey"])

    async def approve(self, item_id: str) -> bool:
        data = await self._post(APPROVE, {"locale": "tr", "paymentTransactionId": item_id})
        return data.get("status") == "success"
