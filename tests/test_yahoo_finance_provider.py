from datetime import date
from unittest.mock import patch

import pandas as pd
import pytest

from market.providers.yahoo_finance import (
    YahooFinanceError,
    YahooFinanceProvider,
)

@pytest.fixture
def provider():
    return YahooFinanceProvider()


@pytest.fixture
def raw_market_data():
    index = pd.DatetimeIndex(
        [
            "2025-01-02",
            "2025-01-03",
            "2025-01-06",
        ],
        tz="America/New_York",
        name="Date",
    )

    return pd.DataFrame(
        {
            "Open": [100.0, 102.0, 104.0],
            "High": [105.0, 106.0, 108.0],
            "Low": [99.0, 101.0, 103.0],
            "Close": [102.0, 104.0, 106.0],
            "Adj Close": [101.0, 104.0, 106.0],
            "Volume": [100000, 120000, 150000],
            "Dividends": [0.0, 1.0, 0.0],
            "Stock Splits": [0.0, 0.0, 2.0],
        },
        index=index,
    )

def test_provider_name(provider):
    assert provider.name == "yahoo_finance"

@patch("market.providers.yahoo_finance.yf.Ticker")
def test_fetch_daily_success(
    mock_ticker,
    provider,
    raw_market_data,
):
    mock_ticker.return_value.history.return_value = (
        raw_market_data
    )

    df = provider.fetch_daily(
        symbol="IBM",
        start_date=date(2025, 1, 2),
        end_date=date(2025, 1, 7),
    )

    assert isinstance(df, pd.DataFrame)

    assert df.shape == (3, 9)

    assert df["close"].tolist() == [
        102.0,
        104.0,
        106.0,
    ]

    assert df["volume"].tolist() == [
        100000,
        120000,
        150000,
    ]

    assert df["adj_close"].tolist() == [
        101.0,
        104.0,
        106.0,
    ]

@patch("market.providers.yahoo_finance.yf.Ticker")
def test_fetch_daily_api_arguments(
    mock_ticker,
    provider,
    raw_market_data,
):
    fake_ticker = mock_ticker.return_value

    fake_ticker.history.return_value = raw_market_data

    provider.fetch_daily(
        symbol=" ibm ",
        start_date=date(2025, 1, 2),
        end_date=date(2025, 1, 7),
    )

    mock_ticker.assert_called_once_with("IBM")

    fake_ticker.history.assert_called_once_with(
        start="2025-01-02",
        end="2025-01-07",
        interval="1d",
        auto_adjust=False,
        actions=True,
        raise_errors=True,
    )

@patch("market.providers.yahoo_finance.yf.Ticker")
def test_standardized_columns(
    mock_ticker,
    provider,
    raw_market_data,
):
    mock_ticker.return_value.history.return_value = (
        raw_market_data
    )

    df = provider.fetch_daily(
        symbol="IBM",
        start_date=date(2025, 1, 2),
        end_date=date(2025, 1, 7),
    )

    expected_columns = [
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

    assert df.columns.tolist() == expected_columns

@patch("market.providers.yahoo_finance.yf.Ticker")
def test_trade_date_normalization(
    mock_ticker,
    provider,
    raw_market_data,
):
    mock_ticker.return_value.history.return_value = (
        raw_market_data.iloc[::-1]
    )

    df = provider.fetch_daily(
        symbol="IBM",
        start_date=date(2025, 1, 2),
        end_date=date(2025, 1, 7),
    )

    assert df["trade_date"].tolist() == [
        date(2025, 1, 2),
        date(2025, 1, 3),
        date(2025, 1, 6),
    ]

    assert df["trade_date"].is_monotonic_increasing

    assert df.index.tolist() == [0, 1, 2]

    assert all(
        type(value) is date
        for value in df["trade_date"]
    )

@patch("market.providers.yahoo_finance.yf.Ticker")
def test_corporate_actions_normalization(
    mock_ticker,
    provider,
    raw_market_data,
):
    mock_ticker.return_value.history.return_value = (
        raw_market_data
    )

    df = provider.fetch_daily(
        symbol="IBM",
        start_date=date(2025, 1, 2),
        end_date=date(2025, 1, 7),
    )

    # Ordinary trading day
    assert pd.isna(df.loc[0, "dividend"])
    assert pd.isna(df.loc[0, "split_ratio"])

    # Dividend event
    assert df.loc[1, "dividend"] == 1.0
    assert pd.isna(df.loc[1, "split_ratio"])

    # Stock split event
    assert pd.isna(df.loc[2, "dividend"])
    assert df.loc[2, "split_ratio"] == 2.0

@patch("market.providers.yahoo_finance.yf.Ticker")
def test_raw_data_not_modified(
    mock_ticker,
    provider,
    raw_market_data,
):
    original_df = raw_market_data.copy(deep=True)

    mock_ticker.return_value.history.return_value = (
        raw_market_data
    )

    provider.fetch_daily(
        symbol="IBM",
        start_date=date(2025, 1, 2),
        end_date=date(2025, 1, 7),
    )

    pd.testing.assert_frame_equal(
        raw_market_data,
        original_df,
    )

@patch("market.providers.yahoo_finance.yf.Ticker")
def test_fetch_daily_network_error(
    mock_ticker,
    provider,
):
    fake_ticker = mock_ticker.return_value

    fake_ticker.history.side_effect = TimeoutError(
        "Request timed out"
    )

    with pytest.raises(
        YahooFinanceError,
        match="Failed to fetch daily data for IBM",
    ) as exc_info:

        provider.fetch_daily(
            symbol="IBM",
            start_date=date(2025, 1, 2),
            end_date=date(2025, 1, 7),
        )

    assert isinstance(
        exc_info.value.__cause__,
        TimeoutError,
    )

    fake_ticker.history.assert_called_once()

@pytest.mark.parametrize(
    "empty_response",
    [
        None,
        pd.DataFrame(),
    ],
    ids=[
        "none_response",
        "empty_dataframe",
    ],
)
@patch("market.providers.yahoo_finance.yf.Ticker")
def test_fetch_daily_empty_response(
    mock_ticker,
    provider,
    empty_response,
):
    fake_ticker = mock_ticker.return_value

    fake_ticker.history.return_value = empty_response

    with pytest.raises(
        YahooFinanceError,
        match="No daily data returned for IBM",
    ):
        provider.fetch_daily(
            symbol="IBM",
            start_date=date(2025, 1, 2),
            end_date=date(2025, 1, 7),
        )

@pytest.mark.parametrize(
    "invalid_symbol",
    [
        "",
        " ",
        "    ",
        "\t",
        "\n",
    ],
)
@patch("market.providers.yahoo_finance.yf.Ticker")
def test_invalid_symbol(
    mock_ticker,
    provider,
    invalid_symbol,
):
    with pytest.raises(
        ValueError,
        match="Symbol must not be empty",
    ):
        provider.fetch_daily(
            symbol=invalid_symbol,
            start_date=date(2025, 1, 2),
            end_date=date(2025, 1, 7),
        )

    mock_ticker.assert_not_called()

@pytest.mark.parametrize(
    "start_date, end_date",
    [
        (
            date(2025, 1, 7),
            date(2025, 1, 2),
        ),
        (
            date(2025, 1, 7),
            date(2025, 1, 7),
        ),
    ],
    ids=[
        "start_after_end",
        "same_start_and_end",
    ],
)
@patch("market.providers.yahoo_finance.yf.Ticker")
def test_invalid_date_range(
    mock_ticker,
    provider,
    start_date,
    end_date,
):
    with pytest.raises(
        ValueError,
        match="start_date must be earlier than end_date",
    ):
        provider.fetch_daily(
            symbol="IBM",
            start_date=start_date,
            end_date=end_date,
        )

    mock_ticker.assert_not_called()

@pytest.mark.parametrize(
    "missing_column",
    [
        "Open",
        "High",
        "Low",
        "Close",
        "Adj Close",
        "Volume",
        "Dividends",
        "Stock Splits",
    ],
)
@patch("market.providers.yahoo_finance.yf.Ticker")
def test_missing_required_column(
    mock_ticker,
    provider,
    raw_market_data,
    missing_column,
):
    incomplete_df = raw_market_data.drop(
        columns=[missing_column]
    )

    fake_ticker = mock_ticker.return_value

    fake_ticker.history.return_value = incomplete_df

    with pytest.raises(
        YahooFinanceError,
        match="Missing columns",
    ) as exc_info:

        provider.fetch_daily(
            symbol="IBM",
            start_date=date(2025, 1, 2),
            end_date=date(2025, 1, 7),
        )

    assert missing_column in str(exc_info.value)

@patch("market.providers.yahoo_finance.yf.Ticker")
def test_invalid_datetime_index(
    mock_ticker,
    provider,
    raw_market_data,
):
    invalid_df = raw_market_data.reset_index(
        drop=True
    )

    fake_ticker = mock_ticker.return_value

    fake_ticker.history.return_value = invalid_df

    with pytest.raises(
        YahooFinanceError,
        match="Expected a DatetimeIndex",
    ):
        provider.fetch_daily(
            symbol="IBM",
            start_date=date(2025, 1, 2),
            end_date=date(2025, 1, 7),
        )

