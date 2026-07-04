"""Prompt construction for the WhatsApp-integrated field assistant.

This module is intentionally verbose in its comments. In humanitarian
settings, the prompt is not just style guidance; it is a control layer for
privacy, safety, uncertainty, and accountability.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_KB_PATH = PROJECT_ROOT / "knowledge" / "program_kb.md"
MAX_USER_CHARS = 4000
PROGRAM_OFFICER_PHONE = "+254 700 000 111"


def load_program_knowledge(path: Path = DEFAULT_KB_PATH) -> str:
    """Load the synthetic program knowledge base used to ground responses.

    Keeping knowledge outside the system prompt makes the assistant easier to
    update in a field deployment: program staff can revise SOP-like content
    without editing code or changing behavioral guardrails.
    """

    return path.read_text(encoding="utf-8")

