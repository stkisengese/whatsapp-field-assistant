"""Utilities for parsing WhatsApp Business Cloud API webhook payloads."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


SUPPORTED_MEDIA_TYPES = {"audio", "voice", "image", "document", "video", "sticker"}


@dataclass(frozen=True)
class IncomingMessage:
    """Normalized representation of a WhatsApp webhook event.

    Meta webhook payloads are deeply nested and contain both user messages and
    delivery-status callbacks. Normalizing them early keeps the rest of the
    application focused on assistant behavior rather than payload plumbing.
    """

    sender_phone: str | None
    message_id: str | None
    message_type: str
    text: str | None
    timestamp: str | None
    raw: dict[str, Any]
    is_status_event: bool = False

