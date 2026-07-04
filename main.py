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
