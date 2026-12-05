"""Telegram interface for the read-only cross-exchange market monitor."""

from __future__ import annotations

import asyncio
import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import Application, ApplicationBuilder, CommandHandler, ContextTypes

from analysis import collect_market_readings, format_report
from settings import Settings, load_settings


logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
LOGGER = logging.getLogger("crypto_signal_bot")


def _authorized(update: Update, settings: Settings) -> bool:
    user = update.effective_user
    chat = update.effective_chat
    return bool(
        user
        and user.id == settings.allowed_user_id
        and chat
        and chat.type == "private"
    )


async def _reply_denied(update: Update) -> None:
    if update.effective_message:
        await update.effective_message.reply_text("Цей бот доступний лише власнику.")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    if not _authorized(update, settings):
        await _reply_denied(update)
        return
    chat = update.effective_chat
    if chat:
        context.application.bot_data["chat_id"] = chat.id
    await update.effective_message.reply_text(
        "Привіт! Я збираю публічні свічки BTC та ETH з п’яти бірж і формую технічний огляд.\n\n"
        "Команди: /scan — новий огляд, /status — налаштування, /help — довідка.\n"
        "Торгові операції не виконую."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    if not _authorized(update, settings):
        await _reply_denied(update)
        return
    await update.effective_message.reply_text(
        "/scan — отримати свіжий аналіз BTC та ETH з п’яти бірж.\n"
        "/status — показати інтервал сканування й таймфрейм.\n"
        "/help — ця довідка.\n\n"
        "Зростальний/спадний ухил — це лише спрощений результат EMA 9/21 та RSI 14; "
        "він не прогнозує майбутню ціну."
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    if not _authorized(update, settings):
        await _reply_denied(update)
        return
    await update.effective_message.reply_text(
        "Статус: працюю\n"
        "Моніторинг: BTC, ETH\n"
        "Біржі: Binance, Bybit, OKX, Kraken, Coinbase Exchange\n"
        f"Таймфрейм: {settings.timeframe}\n"
        f"Період перевірки: кожні {settings.poll_interval_minutes} хв\n"
        "Джерела: публічні ринкові дані; ключі бірж не потрібні."
    )


async def _scan(context: ContextTypes.DEFAULT_TYPE) -> tuple[str, str]:
    settings: Settings = context.application.bot_data["settings"]
    readings = await collect_market_readings(settings.timeframe, settings.candle_limit)
    return format_report(readings, settings.timeframe)


async def scan(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    if not _authorized(update, settings):
        await _reply_denied(update)
        return
    message = update.effective_message
    await message.reply_text("Опитую біржі паралельно, це може зайняти кілька секунд…")
    try:
        report, signature = await _scan(context)
        context.application.bot_data["last_report"] = report
        context.application.bot_data["last_signature"] = signature
        await message.reply_text(report, parse_mode=ParseMode.HTML)
    except Exception:  # noqa: BLE001 - keep the bot responsive on unexpected provider errors.
        LOGGER.exception("Manual market scan failed")
        await message.reply_text("Не вдалося завершити огляд. Спробуй ще раз пізніше.")


async def scheduled_scan(context: ContextTypes.DEFAULT_TYPE) -> None:
    application: Application = context.application
    settings: Settings = application.bot_data["settings"]
    chat_id = application.bot_data.get("chat_id")
    if not chat_id:
        return

    try:
        report, signature = await _scan(context)
        old_signature = application.bot_data.get("last_signature")
        application.bot_data["last_report"] = report
        application.bot_data["last_signature"] = signature
        # Avoid repeatedly sending the same overview; alert only on a consensus change.
        if old_signature is not None and old_signature != signature:
            await context.bot.send_message(chat_id=chat_id, text=report, parse_mode=ParseMode.HTML)
    except Exception:  # noqa: BLE001
        LOGGER.exception("Scheduled market scan failed")


def build_application(settings: Settings) -> Application:
    application = ApplicationBuilder().token(settings.telegram_bot_token).build()
    application.bot_data["settings"] = settings
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("status", status))
    application.add_handler(CommandHandler("scan", scan))
    if application.job_queue:
        application.job_queue.run_repeating(
            scheduled_scan,
            interval=settings.poll_interval_minutes * 60,
            first=30,
            name="consensus-monitor",
        )
    return application


def main() -> None:
    settings = load_settings()
    application = build_application(settings)
    LOGGER.info("Starting read-only Telegram market monitor")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()

