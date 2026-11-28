import hashlib
import hmac
from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4

import httpx

from app.core.config import Settings


@dataclass
class ProviderOrder:
    provider: str
    order_id: str
    amount_paise: int
    currency: str


class PaymentProvider(Protocol):
    name: str

    async def create_order(
        self, *, amount_paise: int, currency: str, receipt: str
    ) -> ProviderOrder: ...

    def verify_webhook_signature(self, *, raw_body: bytes, signature: str) -> bool: ...


def compute_hmac_signature(raw_body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


class MockPaymentProvider:
    """Mocked payment provider for safe local/CI payment lifecycle testing."""

    name = "mock"

    def __init__(self, webhook_secret: str) -> None:
        self._webhook_secret = webhook_secret

    async def create_order(
        self, *, amount_paise: int, currency: str, receipt: str
    ) -> ProviderOrder:
        return ProviderOrder(
            provider=self.name,
            order_id=f"mock_ord_{uuid4().hex[:14]}",
            amount_paise=amount_paise,
            currency=currency,
        )

    def verify_webhook_signature(self, *, raw_body: bytes, signature: str) -> bool:
        if not self._webhook_secret or not signature:
            return False
        expected = compute_hmac_signature(raw_body, self._webhook_secret)
        return hmac.compare_digest(expected, signature)


class RazorpayPaymentProvider:
    """Server-side Razorpay order & webhook signature adapter (no secrets in frontend)."""

    name = "razorpay"

    def __init__(self, key_id: str, key_secret: str, webhook_secret: str) -> None:
        self._key_id = key_id
        self._key_secret = key_secret
        self._webhook_secret = webhook_secret

    async def create_order(
        self, *, amount_paise: int, currency: str, receipt: str
    ) -> ProviderOrder:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://api.razorpay.com/v1/orders",
                auth=(self._key_id, self._key_secret),
                json={"amount": amount_paise, "currency": currency, "receipt": receipt},
            )
            resp.raise_for_status()
            data = resp.json()
        return ProviderOrder(
            provider=self.name,
            order_id=str(data["id"]),
            amount_paise=int(data["amount"]),
            currency=str(data["currency"]),
        )

    def verify_webhook_signature(self, *, raw_body: bytes, signature: str) -> bool:
        if not self._webhook_secret or not signature:
            return False
        expected = compute_hmac_signature(raw_body, self._webhook_secret)
        return hmac.compare_digest(expected, signature)


def build_payment_provider(settings: Settings) -> PaymentProvider:
    if (
        settings.payment_provider == "razorpay"
        and settings.payment_key_id
        and settings.payment_key_secret
    ):
        return RazorpayPaymentProvider(
            key_id=settings.payment_key_id,
            key_secret=settings.payment_key_secret,
            webhook_secret=settings.payment_webhook_secret,
        )
    return MockPaymentProvider(webhook_secret=settings.payment_webhook_secret)
