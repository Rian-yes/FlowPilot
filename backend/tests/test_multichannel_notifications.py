import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from app.notifications.dispatcher import NotificationDispatcher
from app.main import app

def test_get_configured_channels():
    dispatcher = NotificationDispatcher(
        ntfy_topic="custom-topic",
        discord_webhook_url="https://discord.com/api/webhooks/123/abc",
        telegram_bot_token="123456:ABC-DEF",
        telegram_chat_id="987654321",
        generic_webhook_url="https://myhook.site/webhook",
    )
    status = dispatcher.get_configured_channels()
    assert status["ntfy"]["configured"] is True
    assert status["ntfy"]["topic"] == "custom-topic"
    assert status["discord"]["configured"] is True
    assert status["telegram"]["configured"] is True
    assert status["telegram"]["chat_id"] == "987654321"
    assert status["webhook"]["configured"] is True

@pytest.mark.asyncio
async def test_discord_dispatch_payload():
    dispatcher = NotificationDispatcher(discord_webhook_url="https://discord.com/api/webhooks/test")

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value.status_code = 204
        success = await dispatcher.send_discord(
            title="Price Drop Alert",
            message="Item price fell below threshold.",
            click_url="https://shop.example.com",
            changes={"price": {"old": "$100", "new": "$75"}},
        )
        assert success is True
        assert mock_post.called
        kwargs = mock_post.call_args.kwargs
        payload = kwargs.get("json", {})
        assert "embeds" in payload
        embed = payload["embeds"][0]
        assert embed["title"] == "Price Drop Alert"
        assert len(embed["fields"]) == 1
        assert embed["fields"][0]["name"] == "price"

@pytest.mark.asyncio
async def test_telegram_dispatch_payload():
    dispatcher = NotificationDispatcher(
        telegram_bot_token="123:test_token",
        telegram_chat_id="123456"
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value.status_code = 200
        success = await dispatcher.send_telegram(
            title="Interview Status Update",
            message="Application changed to Interview Scheduled",
            click_url="https://jobs.example.com",
            changes={"status": {"old": "Under Review", "new": "Interview Scheduled"}},
        )
        assert success is True
        assert mock_post.called
        payload = mock_post.call_args.kwargs.get("json", {})
        assert payload["chat_id"] == "123456"
        assert "Interview Status Update" in payload["text"]
        assert "Interview Scheduled" in payload["text"]

@pytest.mark.asyncio
async def test_generic_webhook_dispatch():
    dispatcher = NotificationDispatcher(generic_webhook_url="https://hooks.zapier.com/hooks/catch/test")

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value.status_code = 200
        success = await dispatcher.send_generic_webhook(
            payload={"event": "state_change", "id": 42}
        )
        assert success is True
        assert mock_post.called

@pytest.mark.asyncio
async def test_dispatch_state_change_multichannel():
    dispatcher = NotificationDispatcher(
        ntfy_topic="alerts",
        discord_webhook_url="https://discord.com/api/webhooks/mock",
        telegram_bot_token="tok",
        telegram_chat_id="chat",
        generic_webhook_url="https://example.com/hook",
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value.status_code = 200
        results = await dispatcher.dispatch_state_change(
            target_name="Status Board",
            target_url="https://example.com/status",
            changes={"status": {"old": "Degraded", "new": "Operational"}},
        )
        assert results["ntfy"] is True
        assert results["discord"] is True
        assert results["telegram"] is True
        assert results["webhook"] is True

def test_channels_api_endpoint():
    with TestClient(app) as test_client:
        res = test_client.get("/api/v1/events/channels")
        assert res.status_code == 200
        data = res.json()
        assert "ntfy" in data
        assert "discord" in data
        assert "telegram" in data
        assert "webhook" in data

def test_test_notification_api_endpoint():
    with TestClient(app) as test_client:
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value.status_code = 200
            res = test_client.post("/api/v1/events/test-notification", json={
                "channel": "ntfy",
                "title": "Ping Test",
                "message": "Testing multi-channel gateway"
            })
            assert res.status_code == 200
            data = res.json()
            assert data["success"] is True
            assert "ntfy" in data["details"]
