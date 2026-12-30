"""Market data ETL pipeline."""

import argparse
import json
import sqlite3
import sys

from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from market.pipeline_result import PipelineResult

from market.client import fetch_daily, MarketAPIError

from market.config import (
    RAW_DIR,
    REPORT_DIR,
    DB_PATH,
    validate_symbol,
)

from market.models import transform_daily
from market.storage import save_json

from market.repository import MarketRepository
from market.sqlite_repository import SQLiteMarketRepository


def run_pipeline(
    symbol: str,
    replay: Path | None = None,
    *,
    repository: MarketRepository | None = None,
) -> dict:
    """
    Execute the market data ETL pipeline.

    Args:
        symbol: Stock ticker symbol.
        replay: Optional raw snapshot for historical replay.
        repository: Optional market data repository.

    Returns:
        Pipeline execution summary.
    """

    started_at = perf_counter()

    symbol = validate_symbol(symbol)

    # Default repository for backward compatibility
    if repository is None:
        repository = SQLiteMarketRepository(DB_PATH)

    # ------------------------------------------
    # Step 1: Extract or replay market data
    # ------------------------------------------

    if replay is None:

        print(f"[1/4] Fetching {symbol}")

        payload = fetch_daily(symbol)

        now = datetime.now(timezone.utc)

        fetched_at = now.isoformat()

        run_id = now.strftime("%Y%m%dT%H%M%S%fZ")

        snapshot = {
            "source": "alpha_vantage",
            "symbol": symbol,
            "fetched_at": fetched_at,
            "payload": payload,
        }

        raw_path = RAW_DIR / symbol / f"{run_id}.json"

        save_json(raw_path, snapshot)

    else:

        print(f"[1/4] Replaying {replay}")

        raw_path = replay

        snapshot = json.loads(
            raw_path.read_text(encoding="utf-8")
        )

        if snapshot["symbol"] != symbol:
            raise ValueError("Replay symbol mismatch")

        if snapshot["source"] != "alpha_vantage":
            raise ValueError("Unexpected data source")

        payload = snapshot["payload"]

        fetched_at = snapshot["fetched_at"]

        run_id = raw_path.stem

    # ------------------------------------------
    # Step 2: Raw data snapshot
    # ------------------------------------------

    print(f"[2/4] Raw snapshot: {raw_path}")

    # ------------------------------------------
    # Step 3: Transform and validate data
    # ------------------------------------------

    rows, rejected = transform_daily(
        payload,
        symbol,
    )

    report_path = REPORT_DIR / symbol / f"{run_id}.json"

    save_json(report_path, rejected)

    print(
        f"[3/4] Valid: {len(rows)}, "
        f"Rejected: {len(rejected)}"
    )

    if not rows:
        raise ValueError(
            f"No valid market data available for {symbol}"
        )

    # ------------------------------------------
    # Step 4: Load through repository
    # ------------------------------------------

    total = repository.save_prices(
        records=rows,
        fetched_at=fetched_at,
    )

    print(
        f"[4/4] Database rows for {symbol}: {total}"
    )

    # ------------------------------------------
    # Pipeline execution summary
    # ------------------------------------------

    duration_ms = round(
        (perf_counter() - started_at) * 1000,
        2,
    )

    result = PipelineResult(
        run_id=run_id,
        symbol=symbol,
        source="alpha_vantage",
        fetched_at=fetched_at,
        valid_rows=len(rows),
        rejected_rows=len(rejected),
        database_rows=total,
        first_date=rows[0].trade_date,
        latest_date=rows[-1].trade_date,
        latest_close=rows[-1].close,
        duration_ms=duration_ms,
    )

    return result.to_dict()


def main() -> int:

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--symbol",
        default="IBM",
    )

    parser.add_argument(
        "--replay",
        type=Path,
    )

    args = parser.parse_args()

    try:

        result = run_pipeline(
            symbol=args.symbol,
            replay=args.replay,
        )

        print(json.dumps(result, indent=2))

        return 0

    except (
        MarketAPIError,
        ValueError,
        KeyError,
        TypeError,
        OSError,
        sqlite3.Error,
    ) as error:

        print(
            f"Pipeline failed: {error}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(main())