import sqlite3
from unittest.mock import Mock
import pyarrow.parquet as pq
import pytest
from botocore.exceptions import ClientError
from market import lake


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "test.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE daily_prices (" + ",".join(lake.SCHEMA.names) + ")")
        for day in ("2025-12-31", "2026-01-02"):
            conn.execute("INSERT INTO daily_prices VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                         ("AAPL", day, 10, 11, 9, 10, 100, 9.8, None, None, "yahoo_finance", day))
    return path


def test_export(db, tmp_path):
    tag, parts = lake.export(db, tmp_path)
    assert len(parts) == 2
    table = pq.ParquetFile(tmp_path/tag/"trade_year=2025/prices.parquet").read()
    assert table.schema == lake.SCHEMA
    assert table.column("dividend").null_count == 1
    assert lake.export(db, tmp_path)[0] == tag
    query = lake.sql("demo-test", tag, parts)
    assert "2025,2026" in query and f"/{tag}/" in query
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE daily_prices SET adj_close=9")
    assert lake.export(db, tmp_path)[0] != tag


def test_missing_db(tmp_path):
    path = tmp_path / "missing"
    with pytest.raises(sqlite3.OperationalError):
        lake.export(path, tmp_path)
    assert not path.exists()


def test_upload(db, tmp_path):
    tag, parts = lake.export(db, tmp_path)
    client = Mock()
    lake.publish(client, "demo-test", tag, parts)
    assert client.put_object.call_count == 2
    kwargs = client.put_object.call_args.kwargs
    assert kwargs["IfNoneMatch"] == "*"
    client.put_object.side_effect = ClientError(
        {"ResponseMetadata": {"HTTPStatusCode": 412}}, "PutObject")
    client.head_object.return_value = {"Metadata": kwargs["Metadata"]}
    last = list(parts)[-1]
    lake.publish(client, "demo-test", tag, {last: parts[last]})
    with pytest.raises(ValueError):
        lake.publish(client, "demo-test", tag, {last: b"different"})


def test_local_cli(db, tmp_path, monkeypatch):
    monkeypatch.setattr("sys.argv", ["lake", "--db", str(db), "--out", str(tmp_path),
                                   "--bucket", "demo-test"])
    lake.main()
    assert len(list(tmp_path.glob("athena_*.sql"))) == 1
