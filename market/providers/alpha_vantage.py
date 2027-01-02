from datetime import date
from typing import Callable

import pandas as pd

from market.client import MarketAPIError, fetch_daily as fetch_alpha_daily
from market.config import validate_symbol
from market.models import transform_daily


class CoverageError(MarketAPIError):
    """The requested history cannot be verified from this response."""


class AlphaVantageProvider:
    def __init__(self, fetcher: Callable[[str], dict] | None = None):
        self._fetch = fetch_alpha_daily if fetcher is None else fetcher

    @property
    def name(self) -> str:
        return "alpha_vantage"

    def fetch_daily(self, symbol: str, start_date: date, end_date: date) -> pd.DataFrame:
        """Return [start_date, end_date). Check outer bounds, not session gaps."""
        symbol = validate_symbol(symbol)
        if start_date >= end_date:
            raise ValueError("start_date must be earlier than end_date")

        payload = self._fetch(symbol)
        try:
            bars, rejected = transform_daily(payload, symbol)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
            raise MarketAPIError(f"Invalid daily response for {symbol}: {exc}") from exc

        dates = payload["Time Series (Daily)"]
        first, last = min(dates), max(dates)
        start, end = start_date.isoformat(), end_date.isoformat()
        if start < first or end_date.toordinal() > date.fromisoformat(last).toordinal() + 1:
            raise CoverageError(
                f"{symbol}: requested [{start}, {end}), received [{first}, {last}]. "
                "Check trading calendar or use Yahoo Finance for backfill."
            )

        records = [
            (date.fromisoformat(b.trade_date), b.open, b.high, b.low, b.close, b.volume)
            for b in bars if start <= b.trade_date < end
        ]
        if not records:
            raise CoverageError(f"{symbol}: no usable bars in [{start}, {end})")

        df = pd.DataFrame(records, columns=[
            "trade_date", "open", "high", "low", "close", "volume"
        ])
        for column in ("adj_close", "dividend", "split_ratio"):
            df[column] = float("nan")
        df.attrs["rejected"] = [
            r for r in rejected if start <= r["trade_date"] < end
        ]
        return df
