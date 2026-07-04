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


def parse_webhook_payload(payload: dict[str, Any]) -> list[IncomingMessage]:
    """Parse a WhatsApp Cloud API webhook payload into normalized messages.

    The WhatsApp webhook can batch multiple entries and changes. Returning a
    list lets the FastAPI handler acknowledge the webhook once while processing
    each message independently.
    """

    parsed_messages: list[IncomingMessage] = []

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            parsed_messages.extend(_parse_status_events(value))
            parsed_messages.extend(_parse_user_messages(value))

    return parsed_messages


def is_reset_command(text: str | None) -> bool:
    """Return whether a text message should clear conversation memory."""

    if text is None:
        return False

    return text.strip().lower() in {"new", "restart"}


def media_fallback_message(message_type: str) -> str | None:
    """Return a user-facing fallback for unsupported WhatsApp content types."""

    if message_type in {"audio", "voice"}:
        return "I can't listen to voice notes yet. Please type your question in a short message."

    if message_type == "image":
        return "I can see that you sent an image, but I can't read images yet. Please type a short description of what you need."

    if message_type == "document":
        return "I can't open documents here. Please type the question or summarize the document without personal details."

    if message_type in {"video", "sticker"}:
        return "I can only respond to text questions right now. Please type your question."

    return None


def _parse_user_messages(value: dict[str, Any]) -> list[IncomingMessage]:
    """Extract user-generated messages from a webhook change value."""

    messages: list[IncomingMessage] = []

    for raw_message in value.get("messages", []):
        message_type = raw_message.get("type", "unknown")
        messages.append(
            IncomingMessage(
                sender_phone=raw_message.get("from"),
                message_id=raw_message.get("id"),
                message_type=message_type,
                text=_extract_text(raw_message, message_type),
                timestamp=raw_message.get("timestamp"),
                raw=raw_message,
                is_status_event=False,
            )
        )

    return messages


def _parse_status_events(value: dict[str, Any]) -> list[IncomingMessage]:
    """Extract delivery/read status callbacks from a webhook change value."""

    statuses: list[IncomingMessage] = []

    for status in value.get("statuses", []):
        statuses.append(
            IncomingMessage(
                sender_phone=status.get("recipient_id"),
                message_id=status.get("id"),
                message_type=status.get("status", "status"),
                text=None,
                timestamp=status.get("timestamp"),
                raw=status,
                is_status_event=True,
            )
        )

    return statuses


def _extract_text(raw_message: dict[str, Any], message_type: str) -> str | None:
    """Extract text from known text-like WhatsApp message variants."""

    if message_type == "text":
        return raw_message.get("text", {}).get("body")

    if message_type == "button":
        return raw_message.get("button", {}).get("text")

    if message_type == "interactive":
        interactive = raw_message.get("interactive", {})
        if interactive.get("type") == "button_reply":
            return interactive.get("button_reply", {}).get("title")
        if interactive.get("type") == "list_reply":
            return interactive.get("list_reply", {}).get("title")

    return None
