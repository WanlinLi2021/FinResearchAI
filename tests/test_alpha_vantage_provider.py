from datetime import date
from unittest.mock import Mock

import pytest

from market.client import MarketAPIError
from market.providers.alpha_vantage import AlphaVantageProvider, CoverageError
from market.providers.base import MarketDataProvider


def d(day):
    return date(2025, 1, day)


@pytest.fixture
def fetch():
    series = {
        d(i).isoformat(): {
            "1. open": "10", "2. high": "12", "3. low": "9",
            "4. close": "11", "5. volume": "0" if i == 3 else "150",
        } for i in (7, 6, 3, 2)
    }
    return Mock(return_value={
        "Meta Data": {"2. Symbol": "IBM"}, "Time Series (Daily)": series
    })


def test_contract(fetch):
    provider: MarketDataProvider = AlphaVantageProvider(fetch)
    df = provider.fetch_daily(" ibm ", d(2), d(7))
    fetch.assert_called_once_with("IBM")
    assert provider.name == "alpha_vantage"
    assert list(df) == ["trade_date", "open", "high", "low", "close",
                        "volume", "adj_close", "dividend", "split_ratio"]
    assert list(df.trade_date) == [d(2), d(6)]
    assert df.iloc[:, 6:].isna().all().all()
    assert df.iloc[0, 1:6].tolist() == [10, 12, 9, 11, 150]
    assert df.attrs["rejected"] == [
        {"symbol": "IBM", "trade_date": "2025-01-03", "reason": "ZERO_VOLUME"}
    ]


def test_last_available_day(fetch):
    df = AlphaVantageProvider(fetch).fetch_daily("IBM", d(7), d(8))
    assert list(df.trade_date) == [d(7)]
    assert not df.attrs["rejected"]


@pytest.mark.parametrize("a,b", [(1, 7), (2, 9), (3, 4)])
def test_insufficient_history(fetch, a, b):
    with pytest.raises(CoverageError):
        AlphaVantageProvider(fetch).fetch_daily("IBM", d(a), d(b))


@pytest.mark.parametrize("symbol,a,b", [("", 2, 7), ("IBM", 2, 2), ("IBM", 7, 2)])
def test_invalid_input(fetch, symbol, a, b):
    with pytest.raises(ValueError):
        AlphaVantageProvider(fetch).fetch_daily(symbol, d(a), d(b))
    fetch.assert_not_called()


def test_wrong_symbol(fetch):
    with pytest.raises(MarketAPIError, match="symbol mismatch") as err:
        AlphaVantageProvider(fetch).fetch_daily("MSFT", d(2), d(7))
    assert isinstance(err.value.__cause__, ValueError)


def test_client_failure(fetch):
    fetch.side_effect = MarketAPIError("quota")
    with pytest.raises(MarketAPIError, match="quota"):
        AlphaVantageProvider(fetch).fetch_daily("IBM", d(2), d(7))
