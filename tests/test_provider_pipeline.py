import sqlite3
from datetime import date
from unittest.mock import patch

import pandas as pd
import pytest

from market import pipeline, storage
from market.providers.alpha_vantage import AlphaVantageProvider
from market.providers.yahoo_finance import YahooFinanceProvider


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "prices.db"
    monkeypatch.setattr(pipeline, "DB_PATH", path)
    monkeypatch.setattr(pipeline, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(pipeline, "REPORT_DIR", tmp_path / "reports")
    with sqlite3.connect(path) as conn:
        conn.execute(storage.CREATE_TABLE_SQL)
        conn.execute("INSERT INTO daily_prices VALUES "
                     "('IBM','2023-12-29',1,1,1,1,5,'alpha_vantage','2023-12-30')")
    return path


def test_yahoo_migration_and_replay(db):
    data = pd.DataFrame(
        [[10, 12, 9, 11, 10.5, 100, 0.5, 2]],
        columns=list(YahooFinanceProvider.COLUMN_MAPPING),
        index=pd.to_datetime(["2024-01-02"]),
    )
    with patch("market.providers.yahoo_finance.yf.Ticker") as ticker:
        ticker.return_value.history.return_value = data
        with patch("sys.argv", ["pipeline", "--symbol", "IBM",
                               "--provider", "yahoo_finance",
                               "--start-date", "2024-01-02", "--end-date", "2024-01-03"]):
            assert pipeline.main() == 0
        snapshot, = pipeline.RAW_DIR.rglob("*.json")
        result = pipeline.run_pipeline("IBM", replay=snapshot)
        ticker.assert_called_once()
    assert result["source"] == "yahoo_finance"
    assert result["database_rows"] == 2
    with sqlite3.connect(db) as conn:
        assert conn.execute(
            "SELECT source, adj_close, dividend, split_ratio FROM daily_prices ORDER BY trade_date"
        ).fetchall() == [("alpha_vantage", None, None, None), ("yahoo_finance", 10.5, 0.5, 2)]


def test_alpha_replay_rejections(db):
    def fetch(symbol):
        return {"Meta Data": {"2. Symbol": symbol}, "Time Series (Daily)": {
            day: {"1. open": "10", "2. high": "11", "3. low": "9",
                  "4. close": "10", "5. volume": volume}
            for day, volume in [("2024-01-02", "10"), ("2024-01-03", "0")]
        }}

    result = pipeline.run_pipeline("IBM", provider=AlphaVantageProvider(fetch),
                                   start_date=date(2024, 1, 2), end_date=date(2024, 1, 4))
    snapshot, = pipeline.RAW_DIR.rglob("*.json")
    replay = pipeline.run_pipeline("IBM", replay=snapshot)
    assert result["rejected_rows"] == replay["rejected_rows"] == 1
    assert replay["source"] == "alpha_vantage"


def test_missing_dates(db):
    with pytest.raises(ValueError, match="start_date"):
        pipeline.run_pipeline("IBM", provider=YahooFinanceProvider())


def test_no_live_provider_for_replay(db):
    with pytest.raises(ValueError, match="Replay"):
        pipeline.run_pipeline("IBM", replay=db, provider=YahooFinanceProvider())
