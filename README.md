# Cross-Exchange Crypto Signal Bot

A portfolio demo that monitors BTC and ETH spot markets on five exchanges and sends a compact technical overview to a private Telegram chat.

## Telegram preview

These are concept mockups for Telegram Desktop and mobile. Prices are fictional; they are not screenshots of a running bot.

![Telegram bot desktop preview](assets/telegram-preview.svg)

![Telegram bot mobile preview](assets/telegram-preview-mobile.svg)

## Features

- Reads public OHLCV candles from Binance, Bybit, OKX, Kraken, and Coinbase Exchange through CCXT.
- Requests BTC and ETH market data concurrently and tolerates an exchange being unavailable.
- Selects the first available spot pair in this order: USDT, USDC, USD, EUR.
- Calculates EMA 9, EMA 21, and RSI 14 using closed candles only.
- Reports per-exchange market bias and a simple consensus across available exchanges.
- Provides `/start`, `/scan`, `/status`, and `/help` commands.
- Sends a scheduled notification only when the consensus changes.
- Restricts bot access to one configured Telegram user ID.
- Uses no exchange credentials and has no order placement or account access.

## Signal rules

- **Bullish bias:** EMA 9 is above EMA 21 and RSI is from 50 to below 70.
- **Bearish bias:** EMA 9 is below EMA 21 and RSI is above 30 through 50.
- **Neutral:** other indicator combinations.
- **Combined view:** a bullish or bearish consensus is shown when at least three available exchanges agree; fewer than three readings are marked insufficient.

These are intentionally simple, explainable demonstration rules. They are not backtested or presented as a profitable strategy, financial advice, or an instruction to trade.

## Requirements

- Python 3.11 or newer
- A Telegram bot token from `@BotFather`
- Your numeric Telegram user ID
- Internet access to Telegram and the exchanges' public market-data endpoints

Exchange data endpoints, pair availability, geographic access, rate limits, and exchange APIs may change. The report marks individual sources unavailable instead of treating missing data as a signal.

## Setup

1. Create a Telegram bot with `@BotFather` and copy its token.
2. Find your numeric Telegram user ID using a trusted method. Do not send the bot token or ID to anyone.
3. Copy `.env.example` to `.env` and set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_ALLOWED_USER_ID`.
4. Create and activate a virtual environment.
5. Install dependencies and start the bot:

   ```bash
   python -m venv .venv
   # Windows PowerShell
   .\.venv\Scripts\Activate.ps1
   # macOS / Linux: source .venv/bin/activate
   pip install -r requirements.txt
   python bot.py
   ```

6. Open the bot in Telegram and send `/start`, then `/scan`.

The bot token is a secret. Keep `.env` private; it is excluded by `.gitignore`. No cryptocurrency exchange API keys are required.

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | — | Token created with `@BotFather` |
| `TELEGRAM_ALLOWED_USER_ID` | — | Only Telegram user ID allowed to use the bot |
| `POLL_INTERVAL_MINUTES` | `15` | Background scan interval |
| `TIMEFRAME` | `15m` | Candle timeframe used for indicators |
| `CANDLE_LIMIT` | `100` | Candles requested per pair; minimum `60` |

## Project structure

```text
analysis.py    Exchange access, candle handling, indicators, consensus
bot.py         Telegram commands and scheduled notifications
settings.py    Environment configuration and validation
```

## Possible next improvements

- Persist historical readings to SQLite and show signal changes over time.
- Add configurable assets, intervals, and alert thresholds.
- Add a dashboard with exchange availability and price-spread charts.
- Add a documented backtesting module before making any claims about strategy performance.

