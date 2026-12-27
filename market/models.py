from dataclasses import dataclass
from datetime import date
from math import isfinite

from market.config import validate_symbol


@dataclass(frozen=True)
class PriceBar:
    symbol: str
    trade_date: str
    open: float
    high: float
    low: float
    close: float
    volume: int

def parse_bar(symbol: str, day: str, raw: dict) -> PriceBar:
    symbol = validate_symbol(symbol)

    parsed_date = date.fromisoformat(day)

    if parsed_date.isoformat() != day:
        raise ValueError("Invalid date format")

    bar = PriceBar(
        symbol=symbol,
        trade_date=day,
        open=float(raw["1. open"]),
        high=float(raw["2. high"]),
        low=float(raw["3. low"]),
        close=float(raw["4. close"]),
        volume=int(str(raw["5. volume"])),
    )

    prices = (bar.open, bar.high, bar.low, bar.close)

    if not all(isfinite(p) and p > 0 for p in prices):
        raise ValueError(f"Invalid price on {day}")

    if not bar.low <= bar.open <= bar.high:
        raise ValueError(f"Open outside price range on {day}")

    if not bar.low <= bar.close <= bar.high:
        raise ValueError(f"Close outside price range on {day}")

    if bar.volume < 0:
        raise ValueError(f"Negative volume on {day}")

    return bar


def transform_daily(
    payload: dict,
    symbol: str,
) -> tuple[list[PriceBar], list[dict]]:

    symbol = validate_symbol(symbol)

    metadata = payload.get("Meta Data", {})

    if metadata.get("2. Symbol") != symbol:
        raise ValueError("Response symbol mismatch")

    series = payload.get("Time Series (Daily)")

    if not isinstance(series, dict) or not series:
        raise ValueError("Empty daily time series")

    rows = []
    rejected = []

    for day, raw in sorted(series.items()):

        bar = parse_bar(symbol, day, raw)

        if bar.volume == 0:
            rejected.append({
                "symbol": symbol,
                "trade_date": day,
                "reason": "ZERO_VOLUME",
            })
            continue

        rows.append(bar)

    if not rows:
        raise ValueError("No usable market records")

    return rows, rejected