import argparse
import json
import sqlite3
import sys

from datetime import datetime, timezone
from pathlib import Path

from market.client import fetch_daily, MarketAPIError

from market.config import (
    RAW_DIR,
    REPORT_DIR,
    DB_PATH,
    validate_symbol,
)

from market.models import transform_daily

from market.storage import save_json, load_prices


def run_pipeline(
    symbol: str,
    replay: Path | None = None,
) -> dict:

    symbol = validate_symbol(symbol)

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

    print(f"[2/4] Raw snapshot: {raw_path}")

    rows, rejected = transform_daily(payload, symbol)

    report_path = REPORT_DIR / symbol / f"{run_id}.json"

    save_json(report_path, rejected)

    print(
        f"[3/4] Valid: {len(rows)}, "
        f"Rejected: {len(rejected)}"
    )

    total = load_prices(
        DB_PATH,
        rows,
        fetched_at,
    )

    print(f"[4/4] Database rows for {symbol}: {total}")

    summary = {
        "symbol": symbol,
        "source": "alpha_vantage",
        "fetched_at": fetched_at,
        "valid_rows": len(rows),
        "rejected_rows": len(rejected),
        "database_rows": total,
        "first_date": rows[0].trade_date,
        "latest_date": rows[-1].trade_date,
        "latest_close": rows[-1].close,
    }

    return summary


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