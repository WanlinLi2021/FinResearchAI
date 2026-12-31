"""Integration tests for SQLiteMarketRepository."""

import sqlite3

from dataclasses import replace

import pytest

from market.models import PriceBar
from market.sqlite_repository import SQLiteMarketRepository


@pytest.fixture
def sample_bar():

    return PriceBar(
        "IBM",
        "2026-12-24",
        281.59,
        285.779,
        280.985,
        284.53,
        1722487,
    )


@pytest.fixture
def repository(tmp_path):

    db_path = tmp_path / "test_market.db"

    return SQLiteMarketRepository(db_path)


def test_sqlite_repository_save_prices(
    repository,
    sample_bar,
):

    total = repository.save_prices(
        [sample_bar],
        "2026-12-24T22:00:00Z",
    )

    assert total == 1
    assert repository.db_path.exists()


def test_sqlite_repository_idempotent_loading(
    repository,
    sample_bar,
):

    timestamp = "2026-12-24T22:00:00Z"

    first_total = repository.save_prices(
        [sample_bar],
        timestamp,
    )

    second_total = repository.save_prices(
        [sample_bar],
        timestamp,
    )

    assert first_total == 1
    assert second_total == 1

    with sqlite3.connect(repository.db_path) as conn:

        count = conn.execute(
            "SELECT COUNT(*) FROM daily_prices"
        ).fetchone()[0]

    assert count == 1


def test_sqlite_repository_updates_newer_data(
    repository,
    sample_bar,
):

    repository.save_prices(
        [sample_bar],
        "2026-12-24T22:00:00Z",
    )

    revised_bar = replace(
        sample_bar,
        close=284.60,
    )

    repository.save_prices(
        [revised_bar],
        "2026-12-24T23:00:00Z",
    )

    with sqlite3.connect(repository.db_path) as conn:

        close = conn.execute(
            """
            SELECT close
            FROM daily_prices
            WHERE symbol = ?
              AND trade_date = ?
            """,
            ("IBM", "2026-12-24"),
        ).fetchone()[0]

    assert close == pytest.approx(284.60)


def test_sqlite_repository_empty_records(repository):

    total = repository.save_prices(
        [],
        "2026-12-24T22:00:00Z",
    )

    assert total == 0


def test_sqlite_repository_rejects_mixed_symbols(
    repository,
    sample_bar,
):

    another_bar = replace(
        sample_bar,
        symbol="AAPL",
    )

    with pytest.raises(
        ValueError,
        match="same symbol",
    ):

        repository.save_prices(
            [sample_bar, another_bar],
            "2026-12-24T22:00:00Z",
        )