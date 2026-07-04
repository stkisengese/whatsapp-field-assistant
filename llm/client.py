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

    def generate_reply(
        self,
        user_message: str,
        history: Iterable[dict[str, str]] | None = None,
        repeated_message: bool = False,
    ) -> LLMResult:
        """Generate a WhatsApp-ready assistant reply.

        Errors are logged and converted to a short operational fallback because
        field staff need a next step even when the LLM provider is unavailable.
        """

        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=0.2,
                system=self.system_prompt,
                messages=build_anthropic_messages(
                    user_message=user_message,
                    history=history,
                    repeated_message=repeated_message,
                ),
            )
            text = _extract_text_from_response(response)
            if not text:
                raise ValueError("Anthropic returned an empty response")

            return LLMResult(text=text, used_fallback=False)
        except Exception as exc:  # noqa: BLE001 - vendor SDK raises several transport/API exceptions.
            self.logger.exception("LLM generation failed: %s", exc)
            return LLMResult(
                text=DEFAULT_FALLBACK_MESSAGE,
                used_fallback=True,
                error=str(exc),
            )


def _extract_text_from_response(response: object) -> str:
    """Extract plain text from an Anthropic Messages API response."""

    content_blocks = getattr(response, "content", [])
    text_parts: list[str] = []

    for block in content_blocks:
        text = getattr(block, "text", None)
        if text:
            text_parts.append(text)

    return "\n".join(text_parts).strip()
