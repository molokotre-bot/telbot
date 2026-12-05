"""Environment-backed configuration for the portfolio demo."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


load_dotenv()


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    allowed_user_id: int
    poll_interval_minutes: int = 15
    timeframe: str = "15m"
    candle_limit: int = 100


def load_settings() -> Settings:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    user_id_raw = os.getenv("TELEGRAM_ALLOWED_USER_ID", "").strip()

    if not token:
        raise ValueError("Set TELEGRAM_BOT_TOKEN in your .env file.")
    if not user_id_raw:
        raise ValueError("Set TELEGRAM_ALLOWED_USER_ID in your .env file.")

    try:
        allowed_user_id = int(user_id_raw)
        poll_interval = int(os.getenv("POLL_INTERVAL_MINUTES", "15"))
        candle_limit = int(os.getenv("CANDLE_LIMIT", "100"))
    except ValueError as exc:
        raise ValueError("User ID, poll interval, and candle limit must be integers.") from exc

    if poll_interval < 1:
        raise ValueError("POLL_INTERVAL_MINUTES must be at least 1.")
    if candle_limit < 60:
        raise ValueError("CANDLE_LIMIT must be at least 60 for the indicators.")

    return Settings(
        telegram_bot_token=token,
        allowed_user_id=allowed_user_id,
        poll_interval_minutes=poll_interval,
        timeframe=os.getenv("TIMEFRAME", "15m").strip() or "15m",
        candle_limit=candle_limit,
    )

