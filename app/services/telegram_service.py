from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class TelegramService:
    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        *,
        http_timeout_seconds: float = 20.0,
        max_retries: int = 3,
        retry_backoff_seconds: float = 1.0,
    ) -> None:
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.http_timeout_seconds = http_timeout_seconds
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds

    @classmethod
    def from_settings(cls, settings: Settings) -> TelegramService:
        return cls(
            bot_token=settings.telegram_bot_token,
            chat_id=settings.telegram_chat_id,
            http_timeout_seconds=settings.telegram_http_timeout_seconds,
            max_retries=settings.telegram_max_retries,
            retry_backoff_seconds=settings.telegram_retry_backoff_seconds,
        )

    @property
    def configured(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def send_message(self, text: str) -> bool:
        if not self.configured:
            logger.error(
                "telegram_send outcome=skipped reason=not_configured chat_id_set=%s token_set=%s",
                bool(self.chat_id),
                bool(self.bot_token),
            )
            return False

        url = f"{TELEGRAM_API}/bot{self.bot_token}/sendMessage"
        payload: dict[str, Any] = {"chat_id": self.chat_id, "text": text}
        timeout = httpx.Timeout(self.http_timeout_seconds, connect=10.0)

        for attempt in range(1, self.max_retries + 1):
            logger.info(
                "telegram_send event=attempt attempt=%s max_attempts=%s text_len=%s",
                attempt,
                self.max_retries,
                len(text),
            )
            try:
                with httpx.Client(timeout=timeout) as client:
                    r = client.post(url, json=payload)
                    r.raise_for_status()
            except httpx.TimeoutException as e:
                logger.warning(
                    "telegram_send event=timeout attempt=%s max_attempts=%s error=%s",
                    attempt,
                    self.max_retries,
                    e,
                )
                if attempt >= self.max_retries:
                    logger.error(
                        "telegram_send outcome=failed reason=timeout attempts=%s",
                        self.max_retries,
                    )
                    return False
                time.sleep(self.retry_backoff_seconds * attempt)
            except httpx.HTTPStatusError as e:
                code = e.response.status_code
                logger.warning(
                    "telegram_send event=http_error attempt=%s max_attempts=%s status_code=%s",
                    attempt,
                    self.max_retries,
                    code,
                )
                if code not in RETRYABLE_STATUS:
                    logger.error(
                        "telegram_send outcome=failed reason=non_retryable_http status_code=%s",
                        code,
                    )
                    return False
                if attempt >= self.max_retries:
                    logger.error(
                        "telegram_send outcome=failed reason=http_retries_exhausted status_code=%s",
                        code,
                    )
                    return False
                time.sleep(self.retry_backoff_seconds * attempt)
            except httpx.HTTPError as e:
                logger.exception(
                    "telegram_send outcome=failed reason=transport_error attempt=%s error=%s",
                    attempt,
                    e,
                )
                return False
            else:
                logger.info(
                    "telegram_send outcome=success attempt=%s status_code=%s",
                    attempt,
                    r.status_code,
                )
                return True

        logger.error(
            "telegram_send outcome=failed reason=exhausted_retries attempts=%s",
            self.max_retries,
        )
        return False
