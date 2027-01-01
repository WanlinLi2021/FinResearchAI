"""Market data ETL pipeline."""

import argparse
import json
import sqlite3
import sys

from datetime import date, datetime, timezone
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

import pandas as pd

from market.providers.base import MarketDataProvider
from market.models import transform_daily, transform_dataframe
from market.storage import save_json

from market.repository import MarketRepository
from market.sqlite_repository import SQLiteMarketRepository


def run_pipeline(
    symbol: str,
    replay: Path | None = None,
    *,
    provider: MarketDataProvider | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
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

    source = "alpha_vantage"
    frame = None
    if replay is not None and provider is not None:
        raise ValueError("Replay cannot use a live provider")
    if provider is None and (start_date is not None or end_date is not None):
        raise ValueError("Date arguments require a provider")

    if replay is None:

        print(f"[1/4] Fetching {symbol}")

        if provider is None:
            payload = fetch_daily(symbol)
        else:
            if not start_date or not end_date or start_date >= end_date:
                raise ValueError("Provide start_date < end_date")
            source = provider.name
            frame = provider.fetch_daily(symbol, start_date, end_date)
            payload = frame.to_dict(orient="records")
            for item in payload:
                item["trade_date"] = item["trade_date"].isoformat()
                for key, value in item.items():
                    if pd.isna(value):
                        item[key] = None

        now = datetime.now(timezone.utc)

        fetched_at = now.isoformat()

        run_id = now.strftime("%Y%m%dT%H%M%S%fZ")

        snapshot = {
            "source": source,
            "symbol": symbol,
            "fetched_at": fetched_at,
            "payload": payload,
        }

        raw_path = RAW_DIR / symbol / f"{run_id}.json"
        if frame is not None:
            snapshot.update(
                format="daily-v1", rejected=frame.attrs.get("rejected", []),
                start_date=start_date.isoformat(), end_date=end_date.isoformat(),
            )
            raw_path = raw_path.parent / "standardized" / raw_path.name

        save_json(raw_path, snapshot)

    else:

        print(f"[1/4] Replaying {replay}")

        raw_path = replay

        snapshot = json.loads(
            raw_path.read_text(encoding="utf-8")
        )

        if snapshot["symbol"] != symbol:
            raise ValueError("Replay symbol mismatch")

        source = snapshot["source"]
        if snapshot.get("format") == "daily-v1":
            frame = pd.DataFrame(snapshot["payload"])
            frame.attrs["rejected"] = snapshot["rejected"]
        elif "format" in snapshot or source != "alpha_vantage":
            raise ValueError("Unexpected data source")

        payload = snapshot["payload"]

        fetched_at = snapshot["fetched_at"]

        run_id = raw_path.stem

    # ------------------------------------------
    # Step 2: Raw data snapshot
    # ------------------------------------------

    print(f"[2/4] Snapshot: {raw_path}")

    # ------------------------------------------
    # Step 3: Transform and validate data
    # ------------------------------------------

    if frame is None:
        rows, rejected = transform_daily(payload, symbol)
    else:
        rows, rejected = transform_dataframe(frame, symbol)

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
        **({"source": source} if frame is not None else {}),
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
        source=source,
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

    parser.add_argument("--provider", choices=["alpha_vantage", "yahoo_finance"])
    parser.add_argument("--start-date", type=date.fromisoformat)
    parser.add_argument("--end-date", type=date.fromisoformat)
    args = parser.parse_args()
    provider = None
    if args.provider == "alpha_vantage":
        from market.providers.alpha_vantage import AlphaVantageProvider
        provider = AlphaVantageProvider()
    elif args.provider == "yahoo_finance":
        from market.providers.yahoo_finance import YahooFinanceProvider
        provider = YahooFinanceProvider()

    try:

        result = run_pipeline(
            symbol=args.symbol,
            replay=args.replay,
            provider=provider,
            start_date=args.start_date,
            end_date=args.end_date,
        )

        print(json.dumps(result, indent=2))

        return 0

    except (
        MarketAPIError,
        RuntimeError,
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