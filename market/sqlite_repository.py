"""SQLite implementation of the market repository."""

from pathlib import Path

from market.models import PriceBar
from market.storage import load_prices


class SQLiteMarketRepository:
    """Persist market data using the existing SQLite storage."""

    def __init__(self, db_path: Path):
        self.db_path = db_path

    def save_prices(
        self,
        records: list[PriceBar],
        fetched_at: str,
        *,
        source: str = "alpha_vantage",
    ) -> int:
        """Save price records to SQLite."""

        if not records:
            return 0

        symbols = {record.symbol for record in records}

        if len(symbols) != 1:
            raise ValueError(
                "All records must belong to the same symbol."
            )

        return load_prices(
            db_path=self.db_path,
            rows=records,
            source=source,
            fetched_at=fetched_at,
        )