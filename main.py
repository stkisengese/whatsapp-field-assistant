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
