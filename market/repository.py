"""Repository interface for market data persistence."""

from typing import Protocol

from market.models import PriceBar


class MarketRepository(Protocol):
    """Define the persistence contract for market data."""

    def save_prices(
        self,
        records: list[PriceBar],
        fetched_at: str,
        *,
        source: str = "alpha_vantage",
    ) -> int:
        """
        Persist validated price records for a single symbol.

        Args:
            records: Validated OHLCV records.
            fetched_at: Timestamp when the data was fetched.

        Returns:
            Total number of stored records for the symbol
            after persistence. Returns zero for empty input.
        """
        ...