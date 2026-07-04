"""WhatsApp Business Cloud API client for outbound messages."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

import httpx


GRAPH_API_VERSION = "v20.0"
MAX_WHATSAPP_TEXT_CHARS = 4000


@dataclass(frozen=True)
class WhatsAppSendResult:
    """Result of sending a WhatsApp message through Meta's API."""

    ok: bool
    status_code: int | None
    response_text: str | None
    error: str | None = None


class WhatsAppClient:
    """Small wrapper around the WhatsApp Business Cloud API.

    The webhook server should not know Meta request details. Keeping them here
    makes token configuration, retries, and response logging easier to evolve.
    """

    def __init__(
        self,
        access_token: str | None = None,
        phone_number_id: str | None = None,
        graph_api_version: str = GRAPH_API_VERSION,
        timeout_seconds: float = 15.0,
        logger: logging.Logger | None = None,
    ) -> None:
        """Create a WhatsApp client from explicit values or environment."""

        self.access_token = access_token or os.getenv("WHATSAPP_ACCESS_TOKEN")
        self.phone_number_id = phone_number_id or os.getenv("WHATSAPP_PHONE_NUMBER_ID")
        self.graph_api_version = graph_api_version
        self.timeout_seconds = timeout_seconds
        self.logger = logger or logging.getLogger(__name__)

        if not self.access_token:
            raise ValueError("WHATSAPP_ACCESS_TOKEN is required")
        if not self.phone_number_id:
            raise ValueError("WHATSAPP_PHONE_NUMBER_ID is required")

    def send_text(self, recipient_phone: str, text: str) -> WhatsAppSendResult:
        """Send one plain text WhatsApp message to a recipient."""

        payload = {
            "messaging_product": "whatsapp",
            "to": recipient_phone,
            "type": "text",
            "text": {
                "preview_url": False,
                "body": _fit_whatsapp_text(text),
            },
        }
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

        try:
            response = httpx.post(
                self._messages_url(),
                headers=headers,
                json=payload,
                timeout=self.timeout_seconds,
            )
            if response.status_code >= 400:
                self.logger.error(
                    "WhatsApp send failed with status=%s body=%s",
                    response.status_code,
                    response.text,
                )
            return WhatsAppSendResult(
                ok=response.status_code < 400,
                status_code=response.status_code,
                response_text=response.text,
            )
        except httpx.HTTPError as exc:
            self.logger.exception("WhatsApp send request failed: %s", exc)
            return WhatsAppSendResult(
                ok=False,
                status_code=None,
                response_text=None,
                error=str(exc),
            )

    def _messages_url(self) -> str:
        """Build the Meta Graph API messages endpoint URL."""

        return (
            f"https://graph.facebook.com/{self.graph_api_version}/"
            f"{self.phone_number_id}/messages"
        )


def _fit_whatsapp_text(text: str) -> str:
    """Ensure the outbound body fits WhatsApp text message limits."""

    clean_text = text.strip()
    if len(clean_text) <= MAX_WHATSAPP_TEXT_CHARS:
        return clean_text

    return (
        clean_text[: MAX_WHATSAPP_TEXT_CHARS - 80].rstrip()
        + "\n\n[Reply shortened for WhatsApp. Ask one question at a time for more detail.]"
    )
