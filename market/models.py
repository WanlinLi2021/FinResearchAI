"""Market data models and validation."""

from dataclasses import dataclass
from datetime import date
from math import isfinite

import pandas as pd

from market.config import validate_symbol


@dataclass(frozen=True)
class PriceBar:
    """Standardized daily market price record."""

    symbol: str
    trade_date: str
    open: float
    high: float
    low: float
    close: float
    volume: int

    adj_close: float | None = None
    dividend: float | None = None
    split_ratio: float | None = None


def validate_price_bar(bar: PriceBar) -> None:
    """Validate a standardized price record."""

    validate_symbol(bar.symbol)

    parsed_date = date.fromisoformat(bar.trade_date)

    if parsed_date.isoformat() != bar.trade_date:
        raise ValueError("Invalid date format")

    prices = (
        bar.open,
        bar.high,
        bar.low,
        bar.close,
    )

    if not all(isfinite(p) and p > 0 for p in prices):
        raise ValueError(
            f"Invalid price on {bar.trade_date}"
        )

    if not bar.low <= bar.open <= bar.high:
        raise ValueError(
            f"Open outside price range on {bar.trade_date}"
        )

    if not bar.low <= bar.close <= bar.high:
        raise ValueError(
            f"Close outside price range on {bar.trade_date}"
        )

    if bar.volume < 0:
        raise ValueError(
            f"Negative volume on {bar.trade_date}"
        )

    if bar.adj_close is not None:
        if not isfinite(bar.adj_close) or bar.adj_close <= 0:
            raise ValueError(
                f"Invalid adjusted close on {bar.trade_date}"
            )

    if bar.dividend is not None:
        if not isfinite(bar.dividend) or bar.dividend < 0:
            raise ValueError(
                f"Invalid dividend on {bar.trade_date}"
            )

    if bar.split_ratio is not None:
        if not isfinite(bar.split_ratio) or bar.split_ratio <= 0:
            raise ValueError(
                f"Invalid split ratio on {bar.trade_date}"
            )


def parse_bar(
    symbol: str,
    day: str,
    raw: dict,
) -> PriceBar:
    """Parse a legacy Alpha Vantage daily record."""

    symbol = validate_symbol(symbol)

    bar = PriceBar(
        symbol=symbol,
        trade_date=day,
        open=float(raw["1. open"]),
        high=float(raw["2. high"]),
        low=float(raw["3. low"]),
        close=float(raw["4. close"]),
        volume=int(str(raw["5. volume"])),
    )

    validate_price_bar(bar)

    return bar


def transform_daily(
    payload: dict,
    symbol: str,
) -> tuple[list[PriceBar], list[dict]]:
    """Transform a legacy Alpha Vantage response."""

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

def optional_float(value: object) -> float | None:
    """Convert missing Pandas values into Python None."""

    if pd.isna(value):
        return None

    return float(value)

REQUIRED_COLUMNS = {
    "trade_date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "adj_close",
    "dividend",
    "split_ratio",
}

def transform_dataframe(
    df: pd.DataFrame,
    symbol: str,
) -> tuple[list[PriceBar], list[dict]]:
    """Convert standardized market data into PriceBar records."""

    symbol = validate_symbol(symbol)

    if df.empty:
        raise ValueError("Empty market DataFrame")

    missing_columns = REQUIRED_COLUMNS - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing columns: {sorted(missing_columns)}"
        )

    frame = df.copy()

    frame["trade_date"] = pd.to_datetime(
        frame["trade_date"],
        errors="raise",
    ).dt.date

    if frame["trade_date"].isna().any():
        raise ValueError("Missing trade date")

    if frame["trade_date"].duplicated().any():
        raise ValueError("Duplicate trade dates")

    frame = frame.sort_values("trade_date")

    rows: list[PriceBar] = []

    rejected: list[dict] = list(
        df.attrs.get("rejected", [])
    )

    for record in frame.itertuples(index=False):

        day = record.trade_date.isoformat()

        volume = float(record.volume)

        if not isfinite(volume) or not volume.is_integer():
            raise ValueError(
                f"Invalid volume on {day}"
            )

        bar = PriceBar(
            symbol=symbol,
            trade_date=day,
            open=float(record.open),
            high=float(record.high),
            low=float(record.low),
            close=float(record.close),
            volume=int(volume),
            adj_close=optional_float(record.adj_close),
            dividend=optional_float(record.dividend),
            split_ratio=optional_float(record.split_ratio),
        )

        validate_price_bar(bar)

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