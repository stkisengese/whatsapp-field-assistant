"""Tests for WhatsApp webhook payload parsing."""

from whatsapp.parser import (
    is_reset_command,
    media_fallback_message,
    parse_webhook_payload,
)


def test_parse_text_message_payload() -> None:
    """Parse a standard WhatsApp text message event."""

    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": "254700111222",
                                    "id": "wamid.123",
                                    "timestamp": "1710000000",
                                    "type": "text",
                                    "text": {"body": "How do I register someone with no ID?"},
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }

    messages = parse_webhook_payload(payload)

    assert len(messages) == 1
    assert messages[0].sender_phone == "254700111222"
    assert messages[0].message_id == "wamid.123"
    assert messages[0].message_type == "text"
    assert messages[0].text == "How do I register someone with no ID?"
    assert messages[0].is_status_event is False


def test_parse_status_event_payload() -> None:
    """Parse a WhatsApp delivery status event without treating it as a user question."""

    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "statuses": [
                                {
                                    "id": "wamid.outbound",
                                    "recipient_id": "254700111222",
                                    "status": "delivered",
                                    "timestamp": "1710000001",
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }

    messages = parse_webhook_payload(payload)

    assert len(messages) == 1
    assert messages[0].is_status_event is True
    assert messages[0].message_type == "delivered"
    assert messages[0].sender_phone == "254700111222"


def test_media_fallbacks_are_user_friendly() -> None:
    """Return clear fallback text for unsupported content types."""

    assert "voice notes" in media_fallback_message("audio")
    assert "image" in media_fallback_message("image")
    assert "documents" in media_fallback_message("document")
    assert media_fallback_message("text") is None


def test_reset_command_detection() -> None:
    """Detect simple session reset commands."""

    assert is_reset_command("new")
    assert is_reset_command(" Restart ")
    assert not is_reset_command("new beneficiary registration")
