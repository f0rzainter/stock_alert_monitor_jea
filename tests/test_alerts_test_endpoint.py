from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient


def test_test_alert_requires_configuration(api_client):
    client, _ = api_client
    with patch("app.api.alerts.get_settings") as gs:
        s = MagicMock()
        s.telegram_bot_token = ""
        s.telegram_chat_id = ""
        s.telegram_http_timeout_seconds = 20.0
        s.telegram_max_retries = 3
        s.telegram_retry_backoff_seconds = 1.0
        gs.return_value = s
        r = client.post("/api/v1/alerts/test", json={})
        assert r.status_code == 503


def test_test_alert_ok_when_telegram_succeeds(api_client):
    client, _ = api_client
    mock_tg = MagicMock()
    mock_tg.configured = True
    mock_tg.send_message.return_value = True
    with patch("app.api.alerts.TelegramService.from_settings", return_value=mock_tg):
        r = client.post("/api/v1/alerts/test", json={"message": "ping"})
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True
        mock_tg.send_message.assert_called_once()
        assert "ping" in mock_tg.send_message.call_args[0][0]


def test_test_alert_default_body_uses_telegram_formatter(api_client):
    client, _ = api_client
    mock_tg = MagicMock()
    mock_tg.configured = True
    mock_tg.send_message.return_value = True
    with patch("app.api.alerts.TelegramService.from_settings", return_value=mock_tg):
        r = client.post("/api/v1/alerts/test", json={})
        assert r.status_code == 200
        text = mock_tg.send_message.call_args[0][0]
        assert "Stock Alert" in text
        assert "TEST" in text
        assert "Current price: $100.00" in text
        assert "Test alert (API)" in text
