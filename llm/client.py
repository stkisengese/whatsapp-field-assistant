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


class FieldAssistantLLM:
    """Generate grounded replies using Anthropic Claude.

    The wrapper isolates vendor-specific SDK calls from the webhook flow. This
    keeps operational code simple and makes timeout/error behavior testable.
    """

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        max_tokens: int = 450,
        timeout_seconds: float = 20.0,
        logger: logging.Logger | None = None,
    ) -> None:
        """Create an Anthropic client with conservative response limits."""

        self.model = model or os.getenv("ANTHROPIC_MODEL", DEFAULT_MODEL)
        self.max_tokens = max_tokens
        self.logger = logger or logging.getLogger(__name__)
        self.client = Anthropic(
            api_key=api_key or os.getenv("ANTHROPIC_API_KEY"),
            timeout=timeout_seconds,
        )
        self.system_prompt = build_system_prompt()
