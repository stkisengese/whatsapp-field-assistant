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
