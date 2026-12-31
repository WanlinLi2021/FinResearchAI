"""Tests for the market repository interface."""

from market.models import PriceBar
from market.repository import MarketRepository


class FakeMarketRepository:
    """In-memory repository for testing."""

    def __init__(self):
        self.records = {}

    def save_prices(
        self,
        records: list[PriceBar],
        fetched_at: str,
    ) -> int:

        if not records:
            return 0

        symbols = {record.symbol for record in records}

        if len(symbols) != 1:
            raise ValueError(
                "All records must belong to the same symbol."
            )

        for record in records:

            key = (
                record.symbol,
                record.trade_date,
            )

            existing = self.records.get(key)

            if existing is None or fetched_at > existing[1]:
                self.records[key] = (record, fetched_at)

        symbol = records[0].symbol

        return sum(
            1 for key in self.records
            if key[0] == symbol
        )


def persist_market_data(
    repository: MarketRepository,
    records: list[PriceBar],
    fetched_at: str,
) -> int:

    return repository.save_prices(
        records,
        fetched_at,
    )


def test_repository_save_prices():

    repository = FakeMarketRepository()

    records = [
        PriceBar(
            "IBM",
            "2026-12-24",
            281.59,
            285.779,
            280.985,
            284.53,
            1722487,
        )
    ]

    total = persist_market_data(
        repository,
        records,
        "2026-12-24T22:00:00Z",
    )

    assert total == 1
    assert len(repository.records) == 1


def test_repository_idempotent_loading():

    repository = FakeMarketRepository()

    records = [
        PriceBar(
            "IBM",
            "2026-12-24",
            281.59,
            285.779,
            280.985,
            284.53,
            1722487,
        )
    ]

    first_total = persist_market_data(
        repository,
        records,
        "2026-12-24T22:00:00Z",
    )

    second_total = persist_market_data(
        repository,
        records,
        "2026-12-24T22:00:00Z",
    )

    assert first_total == 1
    assert second_total == 1
    assert len(repository.records) == 1