import os
import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

# Ensure dummy env vars so import doesn't fail
os.environ["TELEGRAM_API_ID"] = "12345"
os.environ["TELEGRAM_API_HASH"] = "dummy_hash"

from main import (  # noqa: E402
    schedule_message,
    get_scheduled_messages,
    cancel_scheduled_message,
    send_chat_action,
)
from telegram_api import app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.mark.asyncio
async def test_schedule_message_validation_bounds():
    """Test validation of minutes_from_now in main.py."""
    # Test min bound (< 1)
    res_min = await schedule_message(chat_id=12345, message="Hello", minutes_from_now=0)
    assert "at least 1" in res_min

    # Test max bound (> 525600)
    res_max = await schedule_message(chat_id=12345, message="Hello", minutes_from_now=600000)
    assert "cannot exceed 525600" in res_max

    # Test missing both minutes_from_now and schedule_at
    res_none = await schedule_message(chat_id=12345, message="Hello")
    assert "Either minutes_from_now or schedule_at must be provided" in res_none


@pytest.mark.asyncio
async def test_schedule_message_iso_validation():
    """Test validation of schedule_at in main.py."""
    # Test invalid format
    res_invalid = await schedule_message(
        chat_id=12345, message="Hello", schedule_at="invalid-date"
    )
    assert "Invalid schedule_at format" in res_invalid

    # Test past date
    past_iso = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    res_past = await schedule_message(chat_id=12345, message="Hello", schedule_at=past_iso)
    assert "must be in the future" in res_past


@pytest.mark.asyncio
async def test_schedule_message_success_with_mock():
    """Test successful scheduling call."""
    mock_client = MagicMock()
    mock_client.get_entity = AsyncMock(return_value=MagicMock(id=12345))
    mock_client.send_message = AsyncMock(return_value=MagicMock(id=999))

    with patch("main.client", mock_client):
        res = await schedule_message(chat_id=12345, message="Good morning ❤️", minutes_from_now=60)
        assert "Message scheduled for" in res
        assert mock_client.send_message.called


@pytest.mark.asyncio
async def test_get_scheduled_messages_empty():
    """Test get_scheduled_messages when no messages are scheduled."""
    mock_client = MagicMock()
    mock_client.get_entity = AsyncMock(return_value=MagicMock(id=12345))
    mock_client.get_messages = AsyncMock(return_value=[])

    with patch("main.client", mock_client):
        res = await get_scheduled_messages(chat_id=12345)
        assert "No scheduled messages found" in res


@pytest.mark.asyncio
async def test_get_scheduled_messages_with_items():
    """Test get_scheduled_messages with mock scheduled items."""
    mock_client = MagicMock()
    mock_client.get_entity = AsyncMock(return_value=MagicMock(id=12345))

    mock_msg = MagicMock()
    mock_msg.id = 101
    mock_msg.date = datetime(2026, 9, 14, 8, 0, 0)
    mock_msg.message = "Good morning sunshine!"
    mock_client.get_messages = AsyncMock(return_value=[mock_msg])

    with patch("main.client", mock_client):
        res = await get_scheduled_messages(chat_id=12345)
        assert "Found 1 scheduled message(s)" in res
        assert "ID: 101" in res
        assert "Good morning sunshine!" in res


@pytest.mark.asyncio
async def test_cancel_scheduled_message():
    """Test cancel_scheduled_message call."""
    mock_client = MagicMock()
    mock_client.get_entity = AsyncMock(return_value=MagicMock(id=12345))
    mock_client.delete_messages = AsyncMock(return_value=True)

    with patch("main.client", mock_client):
        res = await cancel_scheduled_message(chat_id=12345, message_id=101)
        assert "successfully cancelled" in res


@pytest.mark.asyncio
async def test_send_chat_action():
    """Test send_chat_action."""
    mock_client = MagicMock()
    mock_client.get_entity = AsyncMock(return_value=MagicMock(id=12345))

    # Mock action async context manager
    action_cm = MagicMock()
    action_cm.__aenter__ = AsyncMock(return_value=None)
    action_cm.__aexit__ = AsyncMock(return_value=None)
    mock_client.action = MagicMock(return_value=action_cm)

    with patch("main.client", mock_client):
        res = await send_chat_action(chat_id=12345, action="typing")
        assert "Chat action 'typing' sent successfully" in res


def test_telegram_api_health():
    """Test health endpoint on FastAPI bridge."""
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "connected" in data


def test_telegram_api_schedule_disconnected():
    """Test that scheduled endpoints cleanly report 503 when client is disconnected."""
    client = TestClient(app)
    response = client.get("/chats/12345/scheduled")
    assert response.status_code == 503
    assert "not connected" in response.json()["detail"]
