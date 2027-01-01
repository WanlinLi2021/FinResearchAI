import json
import sqlite3

from contextlib import closing
from pathlib import Path

from market.models import PriceBar


def save_json(path: Path, data: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS daily_prices (
    symbol TEXT NOT NULL,
    trade_date TEXT NOT NULL,

    open REAL NOT NULL CHECK(open > 0),
    high REAL NOT NULL CHECK(high > 0),
    low REAL NOT NULL CHECK(low > 0),
    close REAL NOT NULL CHECK(close > 0),

    volume INTEGER NOT NULL CHECK(volume > 0),

    source TEXT NOT NULL,
    fetched_at TEXT NOT NULL,

    PRIMARY KEY (symbol, trade_date),

    CHECK(low <= high),
    CHECK(open BETWEEN low AND high),
    CHECK(close BETWEEN low AND high)
);
"""


UPSERT_SQL = """
INSERT INTO daily_prices (
    symbol,
    trade_date,
    open,
    high,
    low,
    close,
    volume,
    source,
    fetched_at
)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)

ON CONFLICT(symbol, trade_date)
DO UPDATE SET
    open = excluded.open,
    high = excluded.high,
    low = excluded.low,
    close = excluded.close,
    volume = excluded.volume,
    source = excluded.source,
    fetched_at = excluded.fetched_at

WHERE excluded.fetched_at >= daily_prices.fetched_at;
"""


def load_prices(
    db_path: Path,
    rows: list[PriceBar],
    fetched_at: str,
) -> int:

    if not rows:
        raise ValueError("Cannot load an empty batch")

    db_path.parent.mkdir(parents=True, exist_ok=True)

    records = [
    (
        row.symbol,
        row.trade_date,
        row.open,
        row.high,
        row.low,
        row.close,
        row.volume,
        "alpha_vantage",
        fetched_at,
    )
    for row in rows
]

    with closing(sqlite3.connect(db_path)) as conn:

        with conn:
            conn.execute(CREATE_TABLE_SQL)

            conn.executemany(
                UPSERT_SQL,
                records,
            )

        result = conn.execute(
            """
            SELECT COUNT(*)
            FROM daily_prices
            WHERE symbol = ?
            """,
            (rows[0].symbol,),
        ).fetchone()

        return result[0]