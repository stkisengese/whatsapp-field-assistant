"""FastAPI webhook server for the WhatsApp-integrated field assistant."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from llm.client import FieldAssistantLLM
from memory.store import ConversationStore
from whatsapp.client import WhatsAppClient
from whatsapp.parser import (
    IncomingMessage,
    is_reset_command,
    media_fallback_message,
    parse_webhook_payload,
)


RESET_REPLY = "Starting a new conversation. Please send your next program question."
EMPTY_TEXT_REPLY = "Please type your program question in a short text message."


def configure_logging() -> logging.Logger:
    """Configure timestamped application logging for field debugging."""

    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    return logging.getLogger("field_assistant")


logger = configure_logging()
app = FastAPI(title="WhatsApp-Integrated Field Assistant")

_store: ConversationStore | None = None
_llm: FieldAssistantLLM | None = None
_whatsapp: WhatsAppClient | None = None


@app.get("/", response_class=PlainTextResponse)
def health_check() -> str:
    """Return a simple health response for Render/Railway uptime checks."""

    return "WhatsApp Field Assistant is running."


@app.get("/webhook", response_class=PlainTextResponse)
def verify_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> str:
    """Verify the webhook with Meta using the configured verify token."""

    expected_token = os.getenv("WHATSAPP_VERIFY_TOKEN")
    if hub_mode == "subscribe" and hub_verify_token == expected_token and hub_challenge:
        logger.info("Webhook verification succeeded at %s", _utc_now())
        return hub_challenge

    logger.warning("Webhook verification failed at %s", _utc_now())
    raise HTTPException(status_code=403, detail="Verification token mismatch")


@app.post("/webhook")
async def receive_webhook(request: Request) -> dict[str, str]:
    """Receive WhatsApp webhook events and process each message."""

    payload = await request.json()
    logger.info("Incoming webhook at %s payload=%s", _utc_now(), payload)

    messages = parse_webhook_payload(payload)
    for message in messages:
        try:
            process_incoming_message(message)
        except Exception as exc:  # noqa: BLE001 - webhook must acknowledge batch even if one item fails.
            logger.exception(
                "Failed to process message_id=%s sender=%s error=%s",
                message.message_id,
                message.sender_phone,
                exc,
            )

    return {"status": "ok"}


def process_incoming_message(message: IncomingMessage) -> None:
    """Route one normalized WhatsApp message through fallback or LLM handling."""

    if message.is_status_event:
        logger.info(
            "Status event at %s recipient=%s message_id=%s status=%s",
            _utc_now(),
            message.sender_phone,
            message.message_id,
            message.message_type,
        )
        return

    if not message.sender_phone:
        logger.warning("Ignoring message with no sender at %s raw=%s", _utc_now(), message.raw)
        return

    logger.info(
        "Incoming message at %s sender=%s message_id=%s type=%s text=%r",
        _utc_now(),
        message.sender_phone,
        message.message_id,
        message.message_type,
        message.text,
    )

    fallback = media_fallback_message(message.message_type)
    if fallback:
        _send_and_log(message.sender_phone, fallback, reason="media_fallback")
        return

    if not message.text or not message.text.strip():
        _send_and_log(message.sender_phone, EMPTY_TEXT_REPLY, reason="empty_text")
        return

    store = get_store()

    if is_reset_command(message.text):
        store.reset(message.sender_phone)
        _send_and_log(message.sender_phone, RESET_REPLY, reason="session_reset")
        return

    repeated_message = store.is_repeated_user_message(message.sender_phone, message.text)
    history = store.get_recent_turns(message.sender_phone, exchange_count=5)
    store.add_turn(message.sender_phone, "user", message.text)

    llm_result = get_llm().generate_reply(
        user_message=message.text,
        history=history,
        repeated_message=repeated_message,
    )
    _send_and_log(
        message.sender_phone,
        llm_result.text,
        reason="llm_fallback" if llm_result.used_fallback else "llm",
        extra={"llm_error": llm_result.error},
    )
    store.add_turn(message.sender_phone, "assistant", llm_result.text)


def get_store() -> ConversationStore:
    """Return the singleton SQLite conversation store."""

    global _store
    if _store is None:
        db_path = os.getenv("SQLITE_DB_PATH", "field_assistant.sqlite3")
        _store = ConversationStore(db_path=db_path)
    return _store


def get_llm() -> FieldAssistantLLM:
    """Return the singleton Anthropic assistant wrapper."""

    global _llm
    if _llm is None:
        _llm = FieldAssistantLLM(logger=logger)
    return _llm


def get_whatsapp() -> WhatsAppClient:
    """Return the singleton WhatsApp Cloud API client."""

    global _whatsapp
    if _whatsapp is None:
        _whatsapp = WhatsAppClient(logger=logger)
    return _whatsapp


def _send_and_log(
    recipient_phone: str,
    text: str,
    reason: str,
    extra: dict[str, Any] | None = None,
) -> None:
    """Send an outbound WhatsApp message and log the result with timestamp."""

    logger.info(
        "Outgoing response at %s recipient=%s reason=%s text=%r extra=%s",
        _utc_now(),
        recipient_phone,
        reason,
        text,
        extra or {},
    )
    result = get_whatsapp().send_text(recipient_phone=recipient_phone, text=text)
    logger.info(
        "WhatsApp send result at %s recipient=%s ok=%s status=%s error=%s",
        _utc_now(),
        recipient_phone,
        result.ok,
        result.status_code,
        result.error,
    )


def _utc_now() -> str:
    """Return an ISO-8601 UTC timestamp for explicit field logs."""

    return datetime.now(timezone.utc).isoformat()
