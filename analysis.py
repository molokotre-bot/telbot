"""Public market-data collection and simple, explainable signal rules."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
from typing import Any

import ccxt.async_support as ccxt


EXCHANGES: tuple[tuple[str, str], ...] = (
    ("Binance", "binance"),
    ("Bybit", "bybit"),
    ("OKX", "okx"),
    ("Kraken", "kraken"),
    ("Coinbase Exchange", "coinbaseexchange"),
)
ASSETS = ("BTC", "ETH")
QUOTE_PREFERENCE = ("USDT", "USDC", "USD", "EUR")

SIGNAL_LABELS = {
    "BULLISH": "🟢 Зростання",
    "BEARISH": "🔴 Спад",
    "NEUTRAL": "🟡 Нейтрально",
    "UNAVAILABLE": "⚪ Немає даних",
}


@dataclass(frozen=True)
class ExchangeReading:
    exchange: str
    asset: str
    symbol: str | None
    last_price: float | None
    ema_fast: float | None
    ema_slow: float | None
    rsi: float | None
    signal: str
    note: str | None = None


def _ema(values: list[float], period: int) -> float:
    """Return the latest EMA using an SMA seed."""
    if len(values) < period:
        raise ValueError(f"Need at least {period} values to calculate EMA.")
    seed = sum(values[:period]) / period
    multiplier = 2 / (period + 1)
    current = seed
    for value in values[period:]:
        current = (value - current) * multiplier + current
    return current


def _rsi(values: list[float], period: int = 14) -> float:
    """Calculate a simple rolling RSI for the latest close."""
    if len(values) < period + 1:
        raise ValueError(f"Need at least {period + 1} values to calculate RSI.")
    changes = [values[index] - values[index - 1] for index in range(1, len(values))]
    recent = changes[-period:]
    gains = sum(change for change in recent if change > 0) / period
    losses = sum(-change for change in recent if change < 0) / period
    if losses == 0:
        return 100.0 if gains > 0 else 50.0
    relative_strength = gains / losses
    return 100 - (100 / (1 + relative_strength))


def _signal(ema_fast: float, ema_slow: float, rsi: float) -> str:
    """Produce a descriptive market bias, not a buy/sell instruction."""
    if ema_fast > ema_slow and 50 <= rsi < 70:
        return "BULLISH"
    if ema_fast < ema_slow and 30 < rsi <= 50:
        return "BEARISH"
    return "NEUTRAL"


def _select_symbol(exchange: Any, asset: str) -> str | None:
    for quote in QUOTE_PREFERENCE:
        symbol = f"{asset}/{quote}"
        market = exchange.markets.get(symbol)
        if market and market.get("spot", True) and market.get("active", True):
            return symbol
    return None


async def _read_exchange_asset(
    exchange_name: str,
    exchange: Any,
    asset: str,
    timeframe: str,
    candle_limit: int,
) -> ExchangeReading:
    symbol = _select_symbol(exchange, asset)
    if symbol is None:
        return ExchangeReading(
            exchange=exchange_name,
            asset=asset,
            symbol=None,
            last_price=None,
            ema_fast=None,
            ema_slow=None,
            rsi=None,
            signal="UNAVAILABLE",
            note="No supported spot pair found (USDT/USDC/USD/EUR).",
        )

    try:
        candles = await exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=candle_limit)
        # CCXT notes that the final candle can still be forming. Use only closed candles.
        closed_candles = candles[:-1]
        closes = [float(candle[4]) for candle in closed_candles if candle[4] is not None]
        if len(closes) < 22:
            raise ValueError("Exchange returned too few closed candles.")

        fast = _ema(closes, 9)
        slow = _ema(closes, 21)
        rsi = _rsi(closes, 14)
        return ExchangeReading(
            exchange=exchange_name,
            asset=asset,
            symbol=symbol,
            last_price=closes[-1],
            ema_fast=fast,
            ema_slow=slow,
            rsi=rsi,
            signal=_signal(fast, slow, rsi),
        )
    except Exception as exc:  # noqa: BLE001 - isolate venue failures per asset.
        return ExchangeReading(
            exchange=exchange_name,
            asset=asset,
            symbol=symbol,
            last_price=None,
            ema_fast=None,
            ema_slow=None,
            rsi=None,
            signal="UNAVAILABLE",
            note=f"{type(exc).__name__}: {exc}",
        )


async def _load_exchange(exchange_name: str, exchange_id: str) -> tuple[str, Any | None, str | None]:
    exchange = None
    try:
        exchange_class = getattr(ccxt, exchange_id)
        exchange = exchange_class({"enableRateLimit": True, "timeout": 15000})
        await exchange.load_markets()
        return exchange_name, exchange, None
    except Exception as exc:  # noqa: BLE001 - report this venue, keep scanning others.
        if exchange is not None:
            with suppress(Exception):
                await exchange.close()
        return exchange_name, None, f"{type(exc).__name__}: {exc}"


async def collect_market_readings(timeframe: str, candle_limit: int) -> dict[str, list[ExchangeReading]]:
    """Fetch BTC and ETH candles from five exchanges concurrently."""
    loaded = await asyncio.gather(
        *(_load_exchange(name, exchange_id) for name, exchange_id in EXCHANGES)
    )
    readings: dict[str, list[ExchangeReading]] = {asset: [] for asset in ASSETS}
    active_exchanges: list[tuple[str, Any]] = []

    for exchange_name, exchange, load_error in loaded:
        if exchange is None:
            for asset in ASSETS:
                readings[asset].append(
                    ExchangeReading(
                        exchange=exchange_name,
                        asset=asset,
                        symbol=None,
                        last_price=None,
                        ema_fast=None,
                        ema_slow=None,
                        rsi=None,
                        signal="UNAVAILABLE",
                        note=f"Market list unavailable: {load_error}",
                    )
                )
        else:
            active_exchanges.append((exchange_name, exchange))

    try:
        tasks = [
            _read_exchange_asset(name, exchange, asset, timeframe, candle_limit)
            for name, exchange in active_exchanges
            for asset in ASSETS
        ]
        results = await asyncio.gather(*tasks)
        for result in results:
            readings[result.asset].append(result)
    finally:
        await asyncio.gather(
            *(exchange.close() for _, exchange in active_exchanges),
            return_exceptions=True,
        )

    # Keep a stable order in the Telegram report.
    for asset in ASSETS:
        readings[asset].sort(key=lambda row: next(
            (index for index, (name, _) in enumerate(EXCHANGES) if name == row.exchange),
            len(EXCHANGES),
        ))
    return readings


def summarize_signal(rows: list[ExchangeReading]) -> tuple[str, str]:
    available = [row for row in rows if row.signal != "UNAVAILABLE"]
    bullish = sum(row.signal == "BULLISH" for row in available)
    bearish = sum(row.signal == "BEARISH" for row in available)
    neutral = sum(row.signal == "NEUTRAL" for row in available)
    if len(available) < 3:
        return "INSUFFICIENT", f"Доступно бірж: {len(available)}/5; замало для зведення."
    if bullish >= 3 and bullish > bearish:
        return "BULLISH", f"Зростальний ухил: {bullish}/{len(available)} бірж."
    if bearish >= 3 and bearish > bullish:
        return "BEARISH", f"Спадний ухил: {bearish}/{len(available)} бірж."
    return "MIXED", f"Змішані показники: зростання {bullish}, спад {bearish}, нейтрально {neutral}."


def format_report(readings: dict[str, list[ExchangeReading]], timeframe: str) -> tuple[str, str]:
    """Return a compact HTML-formatted Telegram report and signal signature."""
    lines = [
        "📊 <b>Огляд ринку</b> · BTC / ETH",
        f"<i>{escape(timeframe)} · {datetime.now(timezone.utc).strftime('%d.%m.%Y %H:%M UTC')} · 5 бірж</i>",
        "",
    ]
    signature_parts: list[str] = []

    for asset in ASSETS:
        rows = readings.get(asset, [])
        overall, explanation = summarize_signal(rows)
        available = [row for row in rows if row.signal != "UNAVAILABLE"]
        bullish = sum(row.signal == "BULLISH" for row in available)
        bearish = sum(row.signal == "BEARISH" for row in available)
        neutral = sum(row.signal == "NEUTRAL" for row in available)
        if asset == "BTC":
            heading = "₿ <b>BITCOIN</b> · BTC"
        else:
            heading = "Ξ <b>ETHEREUM</b> · ETH"
        overall_emoji = {
            "BULLISH": "🟢",
            "BEARISH": "🔴",
            "MIXED": "🟡",
            "INSUFFICIENT": "⚪",
        }.get(overall, "⚪")
        if overall == "BULLISH":
            summary = f"Зростальний ухил · {bullish} з {len(available)} бірж"
        elif overall == "BEARISH":
            summary = f"Спадний ухил · {bearish} з {len(available)} бірж"
        elif overall == "MIXED":
            summary = (
                f"Змішані показники · 🟢 {bullish} зростання · "
                f"🔴 {bearish} спад · 🟡 {neutral} нейтрально"
            )
        else:
            summary = explanation
        lines.extend((heading, f"{overall_emoji} <b>{escape(summary)}</b>"))
        signature_parts.append(f"{asset}:{overall}")
        for row in rows:
            label = SIGNAL_LABELS[row.signal]
            if row.signal == "UNAVAILABLE":
                lines.append(f"{label} · <b>{escape(row.exchange)}</b>")
                continue
            quote = row.symbol.split("/")[-1] if row.symbol else "?"
            ema_relation = "вище" if row.ema_fast > row.ema_slow else "нижче або дорівнює"
            lines.append(
                f"{label} · <b>{escape(row.exchange)}</b> · "
                f"<code>{row.last_price:,.2f} {escape(quote)}</code> · RSI {row.rsi:.1f}\n"
                f"   EMA 9 {ema_relation} EMA 21"
            )
        lines.extend(("", ""))

    lines.extend((
        "<i>Метод: EMA 9/21 + RSI 14 · лише закриті свічки</i>",
        "⚠️ Технічний огляд, не фінансова порада й не команда на торгівлю.",
    ))
    return "\n".join(lines).strip(), "|".join(signature_parts)

