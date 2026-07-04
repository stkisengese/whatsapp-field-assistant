"""Tests for prompt construction and safety guardrails."""

from llm.prompts import (
    MAX_USER_CHARS,
    build_anthropic_messages,
    build_system_prompt,
    build_user_prompt,
)


def test_system_prompt_contains_humanitarian_guardrails() -> None:
    """Ensure the system prompt includes core safety constraints."""

    prompt = build_system_prompt(program_knowledge="Program guidance goes here.")

    assert "Do not make final eligibility decisions" in prompt
    assert "Do not provide medical advice" in prompt
    assert "Do not invent policy" in prompt
    assert "I don't have that information" in prompt
    assert "Swahili" in prompt
    assert "Program guidance goes here." in prompt


def test_user_prompt_includes_history_and_repeat_hint() -> None:
    """Ensure memory and repeated-message handling reach the model."""

    prompt = build_user_prompt(
        user_message="What if the beneficiary lost their ID?",
        history=[
            {"role": "user", "content": "How do I register someone?"},
            {"role": "assistant", "content": "Collect consent first."},
        ],
        repeated_message=True,
    )

    assert "How do I register someone?" in prompt
    assert "Collect consent first." in prompt
    assert "same message again" in prompt
    assert "lost their ID" in prompt


def test_long_user_message_is_truncated() -> None:
    """Ensure long WhatsApp messages cannot overwhelm prompt context."""

    long_message = "x" * (MAX_USER_CHARS + 500)
    prompt = build_user_prompt(user_message=long_message)

    assert "[Message truncated because it was very long." in prompt
    assert len(prompt) < MAX_USER_CHARS + 1000


def test_anthropic_messages_shape() -> None:
    """Ensure prompt construction returns Anthropic-compatible messages."""

    messages = build_anthropic_messages("Translate this to Swahili: thank you")

    assert messages == [
        {
            "role": "user",
            "content": messages[0]["content"],
        }
    ]
    assert "Translate this to Swahili" in messages[0]["content"]
