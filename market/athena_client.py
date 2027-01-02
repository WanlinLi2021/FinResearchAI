"""Bounded SELECT queries against a pinned FinResearch price snapshot."""
import argparse
import json
import os
import re
import time

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from market.config import validate_symbol


class AthenaPrices:
    def __init__(self, client, table, output=None, workgroup="primary"):
        if not re.fullmatch(r"prices_[0-9a-f]{20}", table):
            raise ValueError("Set ATHENA_TABLE to prices_<20 lowercase hex characters>")
        self.client = client
        self.table = table
        self.workgroup = workgroup
        self.output = output

    @classmethod
    def from_env(cls):
        output = os.getenv("ATHENA_OUTPUT")
        bucket = os.getenv("FINRESEARCH_BUCKET") or os.getenv("BUCKET")
        if not output and bucket:
            output = f"s3://{bucket}/athena-results/"
        client = boto3.client(
            "athena", region_name=os.getenv("AWS_REGION", "us-east-1"),
            config=Config(connect_timeout=5, read_timeout=10,
                          retries={"mode": "standard", "total_max_attempts": 3}),
        )
        return cls(client, os.getenv("ATHENA_TABLE", ""), output,
                   os.getenv("ATHENA_WORKGROUP", "primary"))

    def count(self):
        return self._select(f"SELECT count(*) AS total_rows FROM finresearch.{self.table}")

    def prices(self, symbol, year, limit=10):
        ticker = validate_symbol(symbol)
        if len(ticker) > 20 or type(year) is not int or not 1900 <= year <= 2100:
            raise ValueError("Invalid ticker or year")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be 1..100")
        return self._select(f"""
            SELECT symbol, trade_date, "close" AS close_price, adj_close, volume, source
            FROM finresearch.{self.table}
            WHERE trade_year = '{year}' AND symbol = '{ticker}'
            ORDER BY trade_date DESC LIMIT {limit}
        """)

    def _select(self, sql, timeout=60):
        args = dict(QueryString=sql, WorkGroup=self.workgroup,
                    QueryExecutionContext={"Database": "finresearch", "Catalog": "AwsDataCatalog"})
        if self.output:
            args["ResultConfiguration"] = {"OutputLocation": self.output}
        qid = self.client.start_query_execution(**args)["QueryExecutionId"]
        deadline = time.monotonic() + timeout
        delay = 0.5
        while True:
            execution = self.client.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
            status = execution["Status"]
            state = status["State"]
            if state == "SUCCEEDED":
                break
            if state not in ("QUEUED", "RUNNING"):
                raise RuntimeError(f"{qid} {state}: {status.get('StateChangeReason', '')}")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                try:
                    self.client.stop_query_execution(QueryExecutionId=qid)
                except (ClientError, BotoCoreError) as exc:
                    raise TimeoutError(f"{qid} timeout, cancellation unconfirmed") from exc
                raise TimeoutError(f"{qid} timeout, cancellation requested")
            time.sleep(min(delay, remaining))
            delay = min(3, delay * 2)

        rows = []
        header = True
        pages = self.client.get_paginator("get_query_results").paginate(QueryExecutionId=qid)
        for page in pages:
            result = page["ResultSet"]
            columns = result["ResultSetMetadata"]["ColumnInfo"]
            for row in result["Rows"]:
                if header:
                    header = False
                    continue
                record = {}
                for col, cell in zip(columns, row["Data"], strict=True):
                    value = cell.get("VarCharValue")
                    cast = {"bigint": int, "integer": int, "double": float}.get(col["Type"], str)
                    record[col["Name"]] = None if value is None else cast(value)
                rows.append(record)
        stats = execution.get("Statistics", {})
        return dict(table=self.table, query_id=qid, rows=rows,
                    scanned_bytes=stats.get("DataScannedInBytes"),
                    engine_ms=stats.get("EngineExecutionTimeInMillis"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("count")
    prices = commands.add_parser("prices")
    prices.add_argument("symbol")
    prices.add_argument("--year", type=int, required=True)
    prices.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    try:
        client = AthenaPrices.from_env()
        result = (client.count() if args.command == "count"
                  else client.prices(args.symbol, args.year, args.limit))
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, RuntimeError, TimeoutError, BotoCoreError, ClientError) as exc:
        parser.exit(1, f"Athena: {exc}\n")


if __name__ == "__main__":
    main()
