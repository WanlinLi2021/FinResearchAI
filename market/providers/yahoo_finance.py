from datetime import date

import pandas as pd
import yfinance as yf


class YahooFinanceError(RuntimeError):
    """Raised when Yahoo Finance data cannot be retrieved."""


class YahooFinanceProvider:
    """Retrieve and normalize daily Yahoo Finance market data."""

    COLUMN_MAPPING = {
        "Open": "open",
        "High": "high",
        "Low": "low",
        "Close": "close",
        "Adj Close": "adj_close",
        "Volume": "volume",
        "Dividends": "dividend",
        "Stock Splits": "split_ratio",
    }

    OUTPUT_COLUMNS = [
        "trade_date",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "adj_close",
        "dividend",
        "split_ratio",
    ]

    @property
    def name(self) -> str:
        return "yahoo_finance"

    def fetch_daily(
        self,
        symbol: str,
        start_date: date,
        end_date: date,
    ) -> pd.DataFrame:
        """Fetch daily data using a [start_date, end_date) interval."""

        symbol = symbol.strip().upper()

        self._validate_inputs(
            symbol=symbol,
            start_date=start_date,
            end_date=end_date,
        )

        try:
            ticker = yf.Ticker(symbol)

            raw_df = ticker.history(
                start=start_date.isoformat(),
                end=end_date.isoformat(),
                interval="1d",
                auto_adjust=False,
                actions=True,
                raise_errors=True,
            )

        except Exception as exc:
            raise YahooFinanceError(
                f"Failed to fetch daily data for {symbol}"
            ) from exc

        if raw_df is None or raw_df.empty:
            raise YahooFinanceError(
                f"No daily data returned for {symbol}"
            )

        return self._normalize(raw_df)

    @staticmethod
    def _validate_inputs(
        symbol: str,
        start_date: date,
        end_date: date,
    ) -> None:
        """Validate request parameters."""

        if not symbol:
            raise ValueError("Symbol must not be empty")

        if start_date >= end_date:
            raise ValueError(
                "start_date must be earlier than end_date"
            )

    def _normalize(
        self,
        raw_df: pd.DataFrame,
    ) -> pd.DataFrame:
        """Convert Yahoo Finance data into the common schema."""

        missing_columns = (
            set(self.COLUMN_MAPPING) - set(raw_df.columns)
        )

        if missing_columns:
            raise YahooFinanceError(
                f"Missing columns: {sorted(missing_columns)}"
            )

        df = raw_df.copy()

        if not isinstance(df.index, pd.DatetimeIndex):
            raise YahooFinanceError(
                "Expected a DatetimeIndex"
            )

        df["trade_date"] = df.index.date

        df = df.rename(columns=self.COLUMN_MAPPING)

        df["split_ratio"] = df["split_ratio"].replace(
            0.0, float("nan")
        )

        df["dividend"] = df["dividend"].replace(
            0.0, float("nan")
        )

        df = df[self.OUTPUT_COLUMNS]

        df = (
            df.sort_values("trade_date")
            .reset_index(drop=True)
        )

        return df