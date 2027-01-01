from datetime import date
import sqlite3
from unittest.mock import patch

import pandas as pd
import pytest

from market import batch_pipeline as b

START = date(2022, 1, 1)
END = date(2027, 1, 1)


@pytest.fixture
def fetch(tmp_path, monkeypatch):
    monkeypatch.setattr(b.pipeline, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(b.pipeline, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(b.pipeline, "REPORT_DIR", tmp_path / "reports")
    with patch.object(b.YahooFinanceProvider, "fetch_daily") as mock:
        mock.side_effect = data
        yield mock


def data(symbol, start, end, price=10):
    days = [date(2022, 1, 3), date(2026, 12, 31)]
    return pd.DataFrame([dict(trade_date=d, open=10, high=12, low=9, close=11,
                              adj_close=price, volume=100, dividend=None, split_ratio=None)
                         for d in days if start <= d < end])


def run(*symbols, inc=False):
    return b.batch(symbols, START, END, inc, interval=0)


def test_parallel_and_isolation(fetch):
    result = run("aapl", "AAPL", "???", "MSFT")
    assert result["failed"] == 1
    assert fetch.call_count == 2
    assert len(list(b.pipeline.REPORT_DIR.glob("batch/*.json"))) == 1


def test_incremental(fetch):
    run("AAPL")
    result = run("AAPL", inc=True)["results"][0]
    assert result["start"] == "2026-12-24"
    assert result["database_rows"] == 2
    assert result["provider_calls"] == 1


def test_revision(fetch):
    run("AAPL")
    fetch.side_effect = lambda *args: data(*args, price=9)
    result = run("AAPL", inc=True)["results"][0]
    assert result["refresh"] == "overlap_changed"
    assert result["provider_calls"] == 2
    with sqlite3.connect(b.pipeline.DB_PATH) as db:
        assert db.execute("SELECT adj_close FROM daily_prices").fetchall() == [(9,), (9,)]


def test_guard(fetch):
    run("IBM")
    with sqlite3.connect(b.pipeline.DB_PATH) as db:
        db.execute("UPDATE daily_prices SET source='alpha_vantage'")
    assert run("IBM")["failed"] == 1
    assert fetch.call_count == 1


def test_retry(fetch):
    error = b.YahooFinanceError("temporary")
    error.__cause__ = TimeoutError()
    fetch.side_effect = [error, data("AMD", START, END)]
    with patch.object(b.time, "sleep"):
        assert run("AMD")["failed"] == 0
    assert fetch.call_count == 2


def test_retry_limit(fetch):
    error = b.YahooFinanceError("temporary")
    error.__cause__ = TimeoutError()
    fetch.side_effect = error
    with patch.object(b.time, "sleep"):
        assert run("AMD")["failed"] == 1
    assert fetch.call_count == 3
