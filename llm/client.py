"""Anthropic Claude client wrapper for the field assistant."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Iterable

from anthropic import Anthropic

from llm.prompts import build_anthropic_messages, build_system_prompt


DEFAULT_MODEL = "claude-sonnet-4-20250514"
DEFAULT_FALLBACK_MESSAGE = (
    "I can't answer right now because the assistant service is having a problem. "
    "Please contact your Program Officer at +254 700 000 111 if this is urgent."
)


@dataclass(frozen=True)
class LLMResult:
    """Structured result from an assistant generation attempt."""

    text: str
    used_fallback: bool
    error: str | None = None

