import hashlib
import hmac
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.api.routes.instagram import _extract_message_events, _record_instagram_echo, hmac_compare_tokens
from app.services.instagram_service import InstagramService


def test_extracts_inbound_text_message():
    payload = {
        "entry": [{
            "messaging": [{
                "sender": {"id": "customer-1"},
                "recipient": {"id": "business-1"},
                "timestamp": 1730000000000,
                "message": {"mid": "mid-in-1", "text": "Is this kurti available?"},
            }]
        }]
    }

    events = _extract_message_events(payload)

    assert len(events) == 1
    assert events[0]["sender_id"] == "customer-1"
    assert events[0]["recipient_id"] == "business-1"
    assert events[0]["is_echo"] is False
    assert events[0]["text"] == "Is this kurti available?"


def test_extracts_business_echo_instead_of_discarding_it():
    payload = {
        "entry": [{
            "messaging": [{
                "sender": {"id": "business-1"},
                "recipient": {"id": "customer-1"},
                "timestamp": 1730000000000,
                "message": {
                    "mid": "mid-echo-1",
                    "text": "Yes, XL is available.",
                    "is_echo": True,
                },
            }]
        }]
    }

    events = _extract_message_events(payload)

    assert len(events) == 1
    assert events[0]["sender_id"] == "business-1"
    assert events[0]["recipient_id"] == "customer-1"
    assert events[0]["is_echo"] is True
    assert events[0]["text"] == "Yes, XL is available."


def test_extracts_attachment_only_message():
    payload = {
        "entry": [{
            "messaging": [{
                "sender": {"id": "customer-1"},
                "recipient": {"id": "business-1"},
                "message": {
                    "mid": "mid-image-1",
                    "attachments": [{
                        "type": "image",
                        "payload": {"url": "https://example.com/image.jpg"},
                    }],
                },
            }]
        }]
    }

    events = _extract_message_events(payload)

    assert len(events) == 1
    assert events[0]["text"] == "[instagram_attachment:image]"
    assert events[0]["image_url"] == "https://example.com/image.jpg"


def test_webhook_verify_token_uses_constant_time_comparison_semantics():
    assert hmac_compare_tokens("token-value", "token-value")
    assert not hmac_compare_tokens("wrong", "token-value")
    assert not hmac_compare_tokens(None, "token-value")


def test_instagram_signature_validation():
    body = b'{"object":"instagram","entry":[]}'
    secret = "test-app-secret"
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

    assert InstagramService.verify_signature(body, f"sha256={digest}", secret)
    assert not InstagramService.verify_signature(body, f"sha256={digest}", "wrong-secret")
    assert not InstagramService.verify_signature(body, "invalid", secret)


def test_extracts_self_authored_business_message():
    payload = {
        "entry": [{
            "messaging": [{
                "sender": {"id": "business-1"},
                "recipient": {"id": "customer-1"},
                "message": {"mid": "mid-self-1", "text": "We have this in blue.", "is_self": True},
            }]
        }]
    }

    events = _extract_message_events(payload)

    assert len(events) == 1
    assert events[0]["is_echo"] is True



@pytest.mark.asyncio
@pytest.mark.parametrize("text", ["Hi there", "[instagram_attachment:image]"])
async def test_echo_of_a_saved_reply_does_not_pause_automation(text):
    database = SimpleNamespace(
        messages=AsyncMock(), conversations=AsyncMock(),
    )
    database.messages.find_one.return_value = {"meta_message_id": "meta-1"}
    event = {"message_id": "meta-1", "text": text}

    assert await _record_instagram_echo(database, "tenant", "thread", event) == "known_outbound_echo"
    assert database.messages.find_one.await_args.args[0]["client_id"] == "tenant"
    assert database.messages.find_one.await_args.args[0]["conversation_id"] == "thread"
    database.messages.update_one.assert_not_awaited()
    database.conversations.update_one.assert_not_awaited()


@pytest.mark.asyncio
async def test_echo_waits_for_pending_outbound_message_id():
    database = SimpleNamespace(
        messages=AsyncMock(), conversations=AsyncMock(),
    )
    database.messages.find_one.side_effect = [{"delivery_status": "pending"}, {"meta_message_id": "meta-1"}]
    event = {"message_id": "meta-1", "text": "Hi there"}

    with pytest.raises(RuntimeError, match="Waiting for the Instagram outbound message ID"):
        await _record_instagram_echo(database, "tenant", "thread", event)
    assert await _record_instagram_echo(database, "tenant", "thread", event) == "known_outbound_echo"
    database.messages.update_one.assert_not_awaited()
    database.conversations.update_one.assert_not_awaited()


@pytest.mark.asyncio
async def test_unmatched_echo_records_native_reply_and_pauses_automation():
    database = SimpleNamespace(
        messages=AsyncMock(), conversations=AsyncMock(),
    )
    database.messages.find_one.return_value = None
    event = {"message_id": "meta-2", "text": "I'll check for you"}

    assert await _record_instagram_echo(database, "tenant", "thread", event) == "manual_outbound_echo"
    assert database.messages.update_one.await_args.args[1]["$setOnInsert"]["sender_id"] == "human"
    assert database.conversations.update_one.await_args.args[1]["$set"]["automation_enabled"] is False


def test_extracts_voice_note_without_transcription():
    payload = {"entry": [{"messaging": [{
        "sender": {"id": "customer-1"},
        "recipient": {"id": "business-1"},
        "message": {"mid": "mid-audio-1", "attachments": [{
            "type": "audio", "payload": {"url": "https://example.com/audio.m4a"}
        }]},
    }]}]}
    events = _extract_message_events(payload)
    assert len(events) == 1
    assert events[0]["text"] == "[instagram_attachment:audio]"
    assert events[0]["attachment_type"] == "audio"
    assert not events[0].get("image_url")
