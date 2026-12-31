from datetime import date
from typing import Protocol

import pandas as pd


class MarketDataProvider(Protocol):
    """
    Common interface for historical market data providers.

    All providers must return standardized daily OHLCV data.
    """

    @property
    def name(self) -> str:
        """Return the unique provider name."""
        ...

    def fetch_daily(
        self,
        symbol: str,
        start_date: date,
        end_date: date,
    ) -> pd.DataFrame:
        """
        Fetch historical daily market data.

        Parameters
        ----------
        symbol:
            Stock ticker, e.g. IBM.

        start_date:
            Inclusive start date.

        end_date:
            Exclusive end date.

        Returns
        -------
        pd.DataFrame
            Standardized daily market data with columns:

            - trade_date
            - open
            - high
            - low
            - close
            - volume
            - adj_close
            - dividend
            - split_ratio

            Unsupported optional values must be null.
        """
        ...