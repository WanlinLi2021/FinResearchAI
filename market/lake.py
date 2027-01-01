"""Export a consistent SQLite snapshot. AWS is opt-in."""
import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from market.config import DB_PATH, DATA_DIR

F64 = pa.float64()
SCHEMA = pa.schema([
    ("symbol", pa.string()), ("trade_date", pa.date32()),
    ("open", F64), ("high", F64), ("low", F64), ("close", F64),
    ("volume", pa.int64()), ("adj_close", F64), ("dividend", F64),
    ("split_ratio", F64), ("source", pa.string()), ("fetched_at", pa.string()),
])
PREFIX = "finresearch/curated/daily_prices/v1"


def export(db, root):
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        rows = [dict(row) for row in conn.execute(
            "SELECT " + ", ".join(SCHEMA.names) +
            " FROM daily_prices ORDER BY trade_date, symbol"
        )]
    if not rows:
        raise ValueError("daily_prices is empty")
    groups = {}
    for row in rows:
        row["trade_date"] = date.fromisoformat(row["trade_date"])
        groups.setdefault(row["trade_date"].year, []).append(row)

    parts = {}
    for year, records in groups.items():
        table = pa.Table.from_pylist(records, schema=SCHEMA)
        sink = pa.BufferOutputStream()
        pq.write_table(table, sink, compression="snappy")
        body = sink.getvalue().to_pybytes()
        if not pq.ParquetFile(pa.BufferReader(body)).read().equals(table):
            raise ValueError(f"Parquet verification failed for {year}")
        parts[f"trade_year={year}/prices.parquet"] = body
    hashes = {k: hashlib.sha256(v).hexdigest() for k, v in parts.items()}
    tag = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:20]
    for name, body in parts.items():
        path = root / tag / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    print(f"Verified {len(rows)} rows in {len(parts)} partitions at {root / tag}")
    return tag, parts


def publish(client, bucket, tag, parts):
    from botocore.exceptions import ClientError
    for name, body in parts.items():
        key = f"{PREFIX}/{tag}/{name}"
        digest = hashlib.sha256(body).hexdigest()
        try:
            client.put_object(Bucket=bucket, Key=key, Body=body,
                              IfNoneMatch="*", Metadata={"sha256": digest})
        except ClientError as error:
            if error.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
                raise
            if client.head_object(Bucket=bucket, Key=key)["Metadata"].get("sha256") != digest:
                raise ValueError(f"Conflicting S3 object {key}") from error
        print(f"s3://{bucket}/{key}")


def sql(bucket, tag, parts):
    years = sorted(int(key.split("/")[0].split("=")[1]) for key in parts)
    table = f"finresearch.prices_{tag}"
    return f"""CREATE DATABASE IF NOT EXISTS finresearch;

CREATE EXTERNAL TABLE IF NOT EXISTS {table} (
 symbol string, trade_date date, `open` double, high double, low double,
 `close` double, volume bigint, adj_close double, dividend double,
 split_ratio double, source string, fetched_at string
)
PARTITIONED BY (trade_year string)
STORED AS PARQUET
LOCATION 's3://{bucket}/{PREFIX}/{tag}/'
TBLPROPERTIES (
 'projection.enabled'='true',
 'projection.trade_year.type'='integer',
 'projection.trade_year.range'='{years[0]},{years[-1]}'
);

SELECT symbol, source, count(*) AS total_rows, count(adj_close) AS adjusted_rows,
       min(trade_date) AS first_day, max(trade_date) AS last_day
FROM {table}
WHERE trade_year BETWEEN '{years[0]}' AND '{years[-1]}'
GROUP BY symbol, source ORDER BY symbol;

SELECT trade_date, adj_close, volume FROM {table}
WHERE trade_year = '{years[-1]}' AND symbol = 'AAPL'
ORDER BY trade_date DESC LIMIT 10;
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--out", type=Path, default=DATA_DIR / "lake")
    parser.add_argument("--bucket")
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--profile")
    parser.add_argument("--region", default="us-east-1")
    args = parser.parse_args()
    if args.upload and not args.bucket:
        parser.error("--upload requires --bucket")
    if args.bucket is not None and not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", args.bucket):
        parser.error("Use a bucket name without s3:// or a prefix")
    tag, parts = export(args.db, args.out)
    if args.upload:
        import boto3
        session = boto3.Session(profile_name=args.profile, region_name=args.region)
        publish(session.client("s3"), args.bucket, tag, parts)
    if args.bucket:
        path = args.out / f"athena_{tag}.sql"
        path.write_text(sql(args.bucket, tag, parts), encoding="utf-8")
        print(f"Athena SQL: {path}")


if __name__ == "__main__":
    main()
