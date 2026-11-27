"""Razorpay integration: orders, signature verification, Route transfers to consultants.

With no keys configured, a simulated gateway is used so the whole flow works in development."""
import hashlib
import hmac
import uuid
from decimal import Decimal

import httpx

from ..config import settings

API = "https://api.razorpay.com/v1"


def _live() -> bool:
    return bool(settings.razorpay_key_id and settings.razorpay_key_secret)


def _paise(amount: Decimal) -> int:
    return int((amount * 100).quantize(Decimal("1")))


def create_order(amount: Decimal, receipt: str) -> dict:
    if not _live():
        return {"id": f"order_sim_{uuid.uuid4().hex[:14]}", "amount": _paise(amount), "currency": "INR"}
    r = httpx.post(f"{API}/orders", auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
                   json={"amount": _paise(amount), "currency": "INR", "receipt": receipt}, timeout=15)
    r.raise_for_status()
    return r.json()


def _hmac(secret: str, message: bytes) -> str:
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify_payment_signature(order_id: str, payment_id: str, signature: str) -> bool:
    secret = settings.razorpay_key_secret or "sim_secret"
    return hmac.compare_digest(_hmac(secret, f"{order_id}|{payment_id}".encode()), signature)


def sign_for_simulation(order_id: str, payment_id: str) -> str:
    """Dev/test helper that produces the signature Razorpay Checkout would return."""
    return _hmac(settings.razorpay_key_secret or "sim_secret", f"{order_id}|{payment_id}".encode())


def verify_webhook(body: bytes, signature: str) -> bool:
    if not settings.razorpay_webhook_secret:
        return False
    return hmac.compare_digest(_hmac(settings.razorpay_webhook_secret, body), signature)


def transfer_to_linked_account(payment_id: str, account_id: str, amount: Decimal) -> str:
    """Razorpay Route: move consultant's share of a captured payment to their linked account."""
    if not _live():
        return f"trf_sim_{uuid.uuid4().hex[:14]}"
    r = httpx.post(f"{API}/payments/{payment_id}/transfers",
                   auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
                   json={"transfers": [{"account": account_id, "amount": _paise(amount), "currency": "INR"}]},
                   timeout=15)
    r.raise_for_status()
    return r.json()["items"][0]["id"]
