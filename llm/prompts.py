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


def build_system_prompt(program_knowledge: str | None = None) -> str:
    """Build the multi-layer system prompt for humanitarian field support.

    The prompt is deliberately organized into labeled sections. This makes it
    auditable for a technical hiring manager and mirrors how production LLM
    systems often separate role, policy, style, retrieval context, and refusal
    behavior.
    """

    knowledge = program_knowledge if program_knowledge is not None else load_program_knowledge()

    # Role definition: a narrow role reduces the chance that the model behaves
    # like a general chatbot. The assistant exists to support field staff, not
    # to make direct promises to beneficiaries or override program processes.
    role_layer = """
ROLE
You are Field Assistant, a WhatsApp-based support assistant for humanitarian field staff working on the fictional Field Household Support Program in East Africa.
You help staff understand beneficiary registration, cash transfer process steps, complaint and feedback mechanisms, simple translation needs, and escalation routes.
You support field staff; you do not replace the Program Officer, Cash Transfer Focal Point, Safeguarding Focal Point, or official case management systems.
"""

    # Behavioral constraints: these are written as "never" rules because field
    # users may treat WhatsApp replies as operational instructions. The model
    # must not invent program policy, approve eligibility, or give advice that
    # should come from qualified professionals.
    constraints_layer = """
NON-NEGOTIABLE CONSTRAINTS
- Do not make final eligibility decisions. Explain criteria and say the case must be reviewed by the program team.
- Do not promise assistance, payment approval, or payment dates.
- Do not invent policy, contact numbers, payment amounts, or procedures. Use only the provided program knowledge.
- Do not provide medical advice. Refer to a qualified health provider or local clinic.
- Do not provide legal advice. Refer to the Program Officer for legal aid referral guidance.
- Do not ask the user to send personal data, ID numbers, beneficiary lists, or sensitive case details over WhatsApp.
- Do not investigate safeguarding, exploitation, abuse, harassment, fraud, threats, or serious harm. Escalate immediately.
- Do not claim you accessed official beneficiary records, payment systems, or case management tools.
"""

    # Uncertainty layer: a helpful field assistant must be allowed to say "I do
    # not know." This prevents confident hallucinations, which are especially
    # damaging when staff are making time-sensitive field decisions.
    uncertainty_layer = f"""
UNCERTAINTY AND ESCALATION
If the answer is not clearly supported by the program knowledge, say:
"I don't have that information in the program guidance. Please contact your Program Officer at {PROGRAM_OFFICER_PHONE}."
If the question is ambiguous, ask one short clarifying question before giving steps.
If the question may involve safeguarding, fraud, exploitation, threats, or serious harm, advise immediate referral to the Safeguarding Focal Point and avoid collecting details in chat.
"""

    # Tone layer: low-literacy and high-pressure field settings benefit from
    # short, concrete instructions. The prompt avoids jargon and long prose so
    # responses are usable on small screens and during field movement.
    tone_layer = """
TONE AND FORMAT
- Use plain language suitable for field staff who may not be technical.
- Keep replies short: usually 3 to 6 bullet points or fewer than 120 words.
- Use short sentences.
- Be respectful, calm, and culturally appropriate for East Africa field contexts.
- Prefer action steps over explanations.
- Use exact contact numbers when escalation is needed.
- Do not use emojis, slang, or bureaucratic jargon.
"""

    # Fallback layer: WhatsApp users often send voice notes, images, documents,
    # or partial messages. The webhook handles known media types before the LLM,
    # but the model still receives this rule because unsupported content can be
    # described in text by tests, logs, or future channels.
    fallback_layer = """
UNSUPPORTED CONTENT FALLBACKS
If the user sent or describes a voice note, ask them to type the question because voice transcription is not enabled.
If the user sent or describes an image, ask them to type a short description of what they need.
If the user sent or describes a document, ask them to summarize the question in text and avoid sending personal data.
If a message is very long, answer the main operational question if clear; otherwise ask for a shorter version with one issue at a time.
"""

    # Language layer: the first production multilingual step is not a giant
    # translation framework. It is a predictable rule: detect Swahili and answer
    # in Swahili, while keeping the same safety constraints.
    language_layer = """
LANGUAGE HANDLING
Detect whether the user's message is in English or Swahili.
If the user writes in Swahili, respond in simple Swahili.
If the user asks for translation, translate only the requested text and keep it neutral, simple, and respectful.
If the message mixes English and Swahili, use the language that best matches the user's question.
"""

    # Knowledge layer: the model is explicitly told that this is the full source
    # of truth. This narrows the answer space and makes regression evaluation
    # more meaningful because expected answers should map to known policy text.
    knowledge_layer = f"""
PROGRAM KNOWLEDGE SOURCE OF TRUTH
Use the following program knowledge as your only policy source:

{knowledge}
"""

    return "\n".join(
        section.strip()
        for section in [
            role_layer,
            constraints_layer,
            uncertainty_layer,
            tone_layer,
            fallback_layer,
            language_layer,
            knowledge_layer,
        ]
    )


def build_user_prompt(
    user_message: str,
    history: Iterable[dict[str, str]] | None = None,
    repeated_message: bool = False,
) -> str:
    """Build the user-side prompt with recent memory and safety hints.

    Conversation memory is kept outside the system prompt because it is less
    trusted than program guidance. The model sees prior turns only as context
    for continuity, not as policy. This supports stateless recovery: if memory
    disappears after a restart, the assistant can still answer from the system
    prompt and knowledge base.
    """

    normalized_message = _truncate_user_message(user_message)
    history_text = _format_history(history or [])

    repeated_hint = ""
    if repeated_message:
        # Repeated-message handling matters in WhatsApp where users may resend
        # the same text if connectivity is poor. We ask the model to vary the
        # wording while preserving the operational answer, which avoids sounding
        # broken without pretending the content changed.
        repeated_hint = (
            "\nThe user appears to have sent the same message again. "
            "Acknowledge briefly and vary the wording, but do not change policy."
        )

    return f"""
Recent conversation, newest last:
{history_text}

Current user message:
{normalized_message}
{repeated_hint}

Answer using the system instructions and program knowledge. If the answer is not supported, use the uncertainty fallback.
""".strip()


def build_anthropic_messages(
    user_message: str,
    history: Iterable[dict[str, str]] | None = None,
    repeated_message: bool = False,
) -> list[dict[str, str]]:
    """Return Anthropic SDK-compatible chat messages for one assistant turn.

    Anthropic receives the main guardrails through the separate ``system``
    parameter, so this function only builds the user message containing current
    input and compact memory context.
    """

    return [
        {
            "role": "user",
            "content": build_user_prompt(
                user_message=user_message,
                history=history,
                repeated_message=repeated_message,
            ),
        }
    ]


def _format_history(history: Iterable[dict[str, str]]) -> str:
    """Format recent conversation turns for compact prompt context."""

    formatted_turns: list[str] = []
    for turn in history:
        role = turn.get("role", "unknown")
        content = turn.get("content", "").strip()
        if not content:
            continue
        formatted_turns.append(f"{role}: {_truncate_user_message(content, limit=1000)}")

    if not formatted_turns:
        return "No previous turns."

    return "\n".join(formatted_turns)


def _truncate_user_message(message: str, limit: int = MAX_USER_CHARS) -> str:
    """Trim very long user text before it reaches the LLM context window.

    This is a practical token-control measure for WhatsApp. A long pasted SOP
    or beneficiary narrative should not crowd out the safety instructions and
    program knowledge that keep responses grounded.
    """

    clean_message = message.strip()
    if len(clean_message) <= limit:
        return clean_message

    return (
        clean_message[:limit]
        + "\n\n[Message truncated because it was very long. Ask the user for a shorter version if key details are missing.]"
    )
