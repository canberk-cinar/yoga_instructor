import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from src.services.payments import Buyer, CheckoutRequest, PaymentError, build_provider, money, refund_amount
from src.services.payments.iyzico import DETAIL, INIT, IyzicoProvider, auth_headers, init_body, parse_detail

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
REQ = CheckoutRequest(order_id="o1", amount=65050, description="Bire bir ders", item_id="booking-b1",
                      buyer=Buyer(user_id="u1", name="Deniz", surname="Yılmaz", email="d@e.com", ip="1.2.3.4"),
                      callback_url="https://api.test/api/v1/payments/callback")  # fmt: skip


def test_refund_policy():
    start = NOW + timedelta(hours=30)
    assert refund_amount(65000, start, NOW, "member") == 65000
    assert refund_amount(65000, NOW + timedelta(hours=5), NOW, "member") == 32500
    assert refund_amount(65000, NOW - timedelta(minutes=1), NOW, "member") == 0
    assert refund_amount(65000, NOW + timedelta(hours=1), NOW, "trainer") == 65000
    assert refund_amount(65000, NOW + timedelta(hours=1), NOW, "system") == 65000
    assert money(65050) == "650.50" and money(5) == "0.05"


def test_iyzico_signature_follows_iyzwsv2():
    h = auth_headers("key", "secret", "/payment/x", '{"a":1}', random_key="123")
    expected_sig = hmac.new(b"secret", b'123/payment/x{"a":1}', hashlib.sha256).hexdigest()
    decoded = base64.b64decode(h["Authorization"].removeprefix("IYZWSv2 ")).decode()
    assert decoded == f"apiKey:key&randomKey:123&signature:{expected_sig}" and h["x-iyzi-rnd"] == "123"


def test_iyzico_body_and_detail_parsing():
    body = init_body(REQ)
    assert (body["price"], body["paidPrice"], body["currency"], body["basketItems"][0]["price"]) == (
        "650.50",
        "650.50",
        "TRY",
        "650.50",
    )
    assert body["buyer"]["identityNumber"] == "11111111111"  # placeholder: no real ID numbers for card payments
    ok = parse_detail({"status": "success", "paymentStatus": "SUCCESS", "paymentId": "123", "paidPrice": 650.5,
                       "itemTransactions": [{"paymentTransactionId": "987", "itemId": "booking-b1"}]})  # fmt: skip
    assert (ok.status, ok.payment_id, ok.item_id, ok.paid_amount) == ("paid", "123", "987", 65050)
    assert (
        parse_detail({"status": "success", "paymentStatus": "FAILURE", "errorMessage": "Yetersiz bakiye"}).status
        == "failed"
    )
    assert parse_detail({"status": "failure", "errorMessage": "Geçersiz token"}).failure == "Geçersiz token"


async def test_iyzico_adapter_over_http():
    seen: list[tuple[str, dict, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        seen.append((request.url.path, payload, request.headers["Authorization"]))
        if request.url.path == INIT:
            return httpx.Response(
                200, json={"status": "success", "token": "tok1", "paymentPageUrl": "https://pay.test/tok1"}
            )
        if request.url.path == DETAIL:
            return httpx.Response(200, json={"status": "success", "paymentStatus": "SUCCESS", "paymentId": "1",
                                             "paidPrice": "650.50", "itemTransactions": [{"paymentTransactionId": "9"}]})  # fmt: skip
        return httpx.Response(200, json={"status": "failure", "errorMessage": "İade reddedildi"})

    p = IyzicoProvider(
        "https://sandbox.test", "key", "secret", httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    checkout = await p.create_checkout(REQ)
    assert (checkout.token, checkout.page_url) == ("tok1", "https://pay.test/tok1")
    assert (await p.retrieve("tok1")).item_id == "9"
    refund = await p.refund("9", 1000, "1.2.3.4")
    assert not refund.ok and refund.failure == "İade reddedildi"
    assert [s[0] for s in seen] == [INIT, DETAIL, "/payment/refund"] and all(s[2].startswith("IYZWSv2 ") for s in seen)

    down = IyzicoProvider(
        "https://sandbox.test",
        "k",
        "s",
        httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(502, text="<html>"))),
    )
    with pytest.raises(PaymentError):
        await down.create_checkout(REQ)


def test_fake_provider_is_refused_in_prod():
    class S:
        payment_provider, env, app_base_url = "fake", "prod", "http://x"

    with pytest.raises(RuntimeError):
        build_provider(S())


def test_split_iban_and_marketplace_bodies():
    from dataclasses import replace

    from src.services.payments import SubMerchantRequest, split, valid_iban
    from src.services.payments.iyzico import submerchant_body

    assert split(65000, 15) == (9750, 55250) and split(999, 8) == (80, 919)
    assert valid_iban("TR33 0006 1005 1978 6457 8413 26") and not valid_iban("DE89370400440532013000")
    item = init_body(replace(REQ, submerchant_key="sm1", submerchant_price=55250))["basketItems"][0]
    assert (item["subMerchantKey"], item["subMerchantPrice"]) == ("sm1", "552.50")
    personal = submerchant_body(SubMerchantRequest(external_id="u1", kind="personal", legal_name="Elif Kaya", contact_name="Elif",
                                                   contact_surname="Kaya", email="e@x.com", iban="TR33…", address="Moda",
                                                   city="İstanbul", identity_number="10000000146"))  # fmt: skip
    assert personal["subMerchantType"] == "PERSONAL" and "taxNumber" not in personal and personal["identityNumber"]
    company = submerchant_body(SubMerchantRequest(external_id="u2", kind="limited_company", legal_name="Forma Spor Ltd.",
                                                  contact_name="A", contact_surname="B", email="e@x.com", iban="TR33…",
                                                  address="X", city="Ankara", tax_office="Çankaya", tax_number="1234567890"))  # fmt: skip
    assert (company["subMerchantType"], company["taxNumber"], company["legalCompanyTitle"]) == (
        "LIMITED_OR_JOINT_STOCK_COMPANY",
        "1234567890",
        "Forma Spor Ltd.",
    )
