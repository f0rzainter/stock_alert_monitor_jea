from unittest.mock import MagicMock, patch

import httpx

from app.services.telegram_service import TelegramService


def test_send_message_succeeds_first_attempt() -> None:
    ok = MagicMock()
    ok.status_code = 200
    ok.raise_for_status = MagicMock()
    with patch("app.services.telegram_service.httpx.Client") as MockClient:
        inst = MagicMock()
        MockClient.return_value.__enter__.return_value = inst
        inst.post.return_value = ok
        tg = TelegramService("token", "123", max_retries=3)
        assert tg.send_message("hi") is True
        assert inst.post.call_count == 1


def test_send_message_retries_on_timeout_then_succeeds() -> None:
    ok = MagicMock()
    ok.status_code = 200
    ok.raise_for_status = MagicMock()
    with patch("app.services.telegram_service.httpx.Client") as MockClient:
        inst = MagicMock()
        MockClient.return_value.__enter__.return_value = inst
        inst.post.side_effect = [httpx.TimeoutException("timeout"), ok]
        with patch("app.services.telegram_service.time.sleep", return_value=None):
            tg = TelegramService("token", "123", max_retries=3, retry_backoff_seconds=0.01)
            assert tg.send_message("hi") is True
        assert inst.post.call_count == 2


def test_send_message_fails_after_exhausted_timeouts() -> None:
    with patch("app.services.telegram_service.httpx.Client") as MockClient:
        inst = MagicMock()
        MockClient.return_value.__enter__.return_value = inst
        inst.post.side_effect = httpx.TimeoutException("timeout")
        with patch("app.services.telegram_service.time.sleep", return_value=None):
            tg = TelegramService("token", "123", max_retries=2, retry_backoff_seconds=0.01)
            assert tg.send_message("hi") is False
        assert inst.post.call_count == 2


def test_send_message_non_retryable_http_error() -> None:
    err = httpx.HTTPStatusError(
        "bad",
        request=MagicMock(),
        response=MagicMock(status_code=400),
    )
    with patch("app.services.telegram_service.httpx.Client") as MockClient:
        inst = MagicMock()
        MockClient.return_value.__enter__.return_value = inst
        inst.post.side_effect = err
        tg = TelegramService("token", "123", max_retries=3)
        assert tg.send_message("hi") is False
        assert inst.post.call_count == 1
