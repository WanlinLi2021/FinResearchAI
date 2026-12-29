"""Unit tests for the market ETL pipeline."""

import json

from unittest.mock import create_autospec, patch

import pytest

from market.models import PriceBar
from market.pipeline import run_pipeline
from market.repository import MarketRepository


@pytest.fixture
def mock_repository():

    return create_autospec(
        MarketRepository,
        instance=True,
    )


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
def replay_file(tmp_path):

    snapshot = {
        "source": "alpha_vantage",
        "symbol": "IBM",
        "fetched_at": "2026-12-24T22:00:00Z",
        "payload": {},
    }

    path = tmp_path / "snapshot.json"

    path.write_text(
        json.dumps(snapshot),
        encoding="utf-8",
    )

    return path


def test_pipeline_repository_injection(
    mock_repository,
    sample_bar,
    replay_file,
):

    mock_repository.save_prices.return_value = 100

    with (
        patch(
            "market.pipeline.transform_daily",
            return_value=([sample_bar], []),
        ),
        patch("market.pipeline.save_json"),
        patch("market.pipeline.fetch_daily") as mock_fetch,
    ):

        result = run_pipeline(
            symbol="IBM",
            replay=replay_file,
            repository=mock_repository,
        )

    assert result["symbol"] == "IBM"
    assert result["valid_rows"] == 1
    assert result["database_rows"] == 100
    assert result["latest_close"] == sample_bar.close

    mock_repository.save_prices.assert_called_once_with(
        records=[sample_bar],
        fetched_at="2026-12-24T22:00:00Z",
    )

    mock_fetch.assert_not_called()


def test_pipeline_default_sqlite_repository(
    sample_bar,
    replay_file,
):

    with (
        patch(
            "market.pipeline.transform_daily",
            return_value=([sample_bar], []),
        ),
        patch("market.pipeline.save_json"),
        patch(
            "market.pipeline.SQLiteMarketRepository"
        ) as mock_sqlite,
    ):

        mock_sqlite.return_value.save_prices.return_value = 1

        result = run_pipeline(
            symbol="IBM",
            replay=replay_file,
        )

    mock_sqlite.assert_called_once()

    mock_sqlite.return_value.save_prices.assert_called_once()

    assert result["database_rows"] == 1


def test_pipeline_no_valid_rows(
    mock_repository,
    replay_file,
):

    with (
        patch(
            "market.pipeline.transform_daily",
            return_value=([], []),
        ),
        patch("market.pipeline.save_json"),
    ):

        with pytest.raises(
            ValueError,
            match="No valid market data",
        ):

            run_pipeline(
                symbol="IBM",
                replay=replay_file,
                repository=mock_repository,
            )

    mock_repository.save_prices.assert_not_called()


def test_pipeline_repository_failure(
    mock_repository,
    sample_bar,
    replay_file,
):

    mock_repository.save_prices.side_effect = RuntimeError(
        "Database unavailable"
    )

    with (
        patch(
            "market.pipeline.transform_daily",
            return_value=([sample_bar], []),
        ),
        patch("market.pipeline.save_json"),
    ):

        with pytest.raises(
            RuntimeError,
            match="Database unavailable",
        ):

            run_pipeline(
                symbol="IBM",
                replay=replay_file,
                repository=mock_repository,
            )


def test_pipeline_replay_symbol_mismatch(
    mock_repository,
    replay_file,
):

    with pytest.raises(
        ValueError,
        match="Replay symbol mismatch",
    ):

        run_pipeline(
            symbol="MSFT",
            replay=replay_file,
            repository=mock_repository,
        )

    mock_repository.save_prices.assert_not_called()