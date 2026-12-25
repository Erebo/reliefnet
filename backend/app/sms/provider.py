from abc import ABC, abstractmethod
from typing import Dict, Any
import base64
import hashlib
import hmac
import logging

logger = logging.getLogger("reliefnet.sms")


def compute_twilio_signature(url: str, params: Dict[str, str], secret: str) -> str:
    """Compute Twilio's X-Twilio-Signature (HMAC-SHA1 + base64 over URL + sorted params)."""
    data = url + "".join(f"{k}{params[k]}" for k in sorted(params.keys()))
    digest = hmac.new(secret.encode("utf-8"), data.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode("ascii")


def verify_twilio_signature(url: str, params: Dict[str, str], signature: str, secret: str) -> bool:
    if not secret or not signature:
        return False
    expected = compute_twilio_signature(url, params, secret)
    return hmac.compare_digest(expected, signature.strip())


def compute_infobip_signature(raw_body: bytes, secret: str) -> str:
    """Compute HMAC-SHA256 hex digest over the raw webhook request body."""
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def verify_infobip_signature(raw_body: bytes, signature: str, secret: str) -> bool:
    if not secret or not signature:
        return False
    provided = signature.strip()
    if provided.lower().startswith("sha256="):
        provided = provided[7:]
    expected = compute_infobip_signature(raw_body, secret)
    return hmac.compare_digest(expected.lower(), provided.lower())


class SmsProvider(ABC):
    """Abstract base provider for SMS gateways (Twilio, Infobip, local telcos, Mock)."""

    @abstractmethod
    async def send_sms(self, to_number: str, message: str) -> Dict[str, Any]:
        pass

    @abstractmethod
    def verify_webhook_signature(self, payload: bytes, signature: str, *, url: str = "", params: Dict[str, str] | None = None) -> bool:
        pass


class MockSmsProvider(SmsProvider):
    """Mock SMS provider used for outbound testing; webhook signatures still require HMAC validation."""

    async def send_sms(self, to_number: str, message: str) -> Dict[str, Any]:
        logger.info(f"[MOCK SMS DISPATCHED] To: {to_number} | Message: {message}")
        return {
            "status": "delivered",
            "provider": "MockSmsProvider",
            "recipient": to_number,
            "message_sid": f"SM_MOCK_{hash(to_number + message)}"
        }

    def verify_webhook_signature(self, payload: bytes, signature: str, *, url: str = "", params: Dict[str, str] | None = None) -> bool:
        from backend.app.core.config import settings
        secret = (settings.SMS_WEBHOOK_SECRET or settings.SMS_API_SECRET or "").strip()
        if not secret:
            return False
        if params is not None and url and verify_twilio_signature(url, params, signature, secret):
            return True
        return verify_infobip_signature(payload, signature, secret)


def get_sms_provider() -> SmsProvider:
    return MockSmsProvider()
