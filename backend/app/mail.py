"""Small outbound mail port. Messages carry one-time links and are never logged or stored."""

import logging
from typing import Protocol

import httpx

from app.config import Settings

RESEND = "https://api.resend.com/emails"
logger = logging.getLogger(__name__)


class Mailer(Protocol):
    def send(self, to: str, subject: str, text: str) -> None: ...


class ResendMailer:
    def __init__(self, settings: Settings, *, transport: httpx.BaseTransport | None = None):
        self._sender = settings.email_from
        self._key = settings.resend_api_key
        self._live_forbidden = settings.env == "test" and transport is None
        self._transport = transport

    def send(self, to: str, subject: str, text: str) -> None:
        """Best effort. A member retries a lost message by registering again."""
        if self._live_forbidden:
            raise RuntimeError("Test mail requires an explicit transport")
        try:
            with httpx.Client(
                transport=self._transport, trust_env=False, follow_redirects=False, timeout=10,
            ) as client:
                response = client.post(
                    RESEND,
                    headers={"Authorization": "Bearer " + self._key.get_secret_value()},
                    json={"from": self._sender, "to": [to], "subject": subject, "text": text},
                )
        except httpx.HTTPError:
            logger.warning("Email delivery failed: provider unreachable")
            return
        if not response.is_success:
            # The status alone. Provider bodies may repeat the recipient.
            logger.warning("Email delivery failed: provider status %s", response.status_code)


def create_mailer(settings: Settings) -> Mailer | None:
    """None means delivery is off and registration is unavailable."""
    if not settings.email_enabled:
        return None
    if not settings.resend_api_key.get_secret_value().strip() or not settings.email_from.strip():
        raise RuntimeError("Email delivery requires RESEND_API_KEY and UNLEAK_EMAIL_FROM")
    return ResendMailer(settings)
