"""Yahoo daily batch. End dates are exclusive. Use one batch process per database."""
import argparse
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from math import isclose
from threading import Lock
from zoneinfo import ZoneInfo

from market import pipeline
from market.config import validate_symbol
from market.providers.yahoo_finance import YahooFinanceProvider, YahooFinanceError
from market.storage import save_json

UNIVERSES = {"technology": ("AAPL", "MSFT", "NVDA", "AMD", "AVGO")}


class Gate:
    """Space provider calls across threads, including retries."""
    def __init__(self, interval=1.0):
        self.lock = Lock()
        self.interval = interval
        self.next_call = 0.0

    def wait(self):
        with self.lock:
            time.sleep(max(0, self.next_call - time.monotonic()))
            self.next_call = time.monotonic() + self.interval


def history(symbol, start, end):
    if not pipeline.DB_PATH.exists():
        return []
    with closing(sqlite3.connect(pipeline.DB_PATH)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='daily_prices'").fetchone():
            return []
        rows = db.execute(
            "SELECT trade_date, source, adj_close FROM daily_prices "
            "WHERE symbol=? AND trade_date>=? AND trade_date<? ORDER BY trade_date",
            (symbol, start.isoformat(), end.isoformat()),
        ).fetchall()
    if any(source != "yahoo_finance" for _, source, _ in rows):
        raise ValueError("Other source in requested window; refusing overwrite")
    return rows


class BatchProvider:
    name = "yahoo_finance"

    def __init__(self, gate):
        self.gate = gate
        self.calls = 0

    def fetch_daily(self, symbol, start_date, end_date):
        for attempt in range(3):
            self.gate.wait()
            self.calls += 1
            try:
                return YahooFinanceProvider().fetch_daily(symbol, start_date, end_date)
            except YahooFinanceError as exc:
                if attempt == 2 or exc.__cause__ is None:
                    raise
                time.sleep(2 ** attempt)


def batch(symbols, start, end, incremental=False, workers=3, interval=1.0):
    if start >= end:
        raise ValueError("Expected start < end")
    gate = Gate(interval)
    symbols = list(dict.fromkeys(s.strip().upper() for s in symbols))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")

    def process(symbol):
        provider = BatchProvider(gate)
        info = {"symbol": symbol}
        try:
            validate_symbol(symbol)
            rows = history(symbol, start, end)
            since = start
            if incremental and rows:
                first = date.fromisoformat(rows[0][0])
                last = date.fromisoformat(rows[-1][0])
                if first <= start + timedelta(days=7) and rows[-1][2] is not None:
                    since = max(start, last - timedelta(days=7))
            if since > start:
                # Probe before writing. A dividend can change all earlier adjusted closes.
                frame = provider.fetch_daily(symbol, since, end)
                current = dict(zip(frame.trade_date, frame.adj_close))
                overlap = [(date.fromisoformat(d), price) for d, _, price in rows
                           if d >= since.isoformat()]
                if any(price is None or day not in current or
                       not isclose(price, current[day], rel_tol=1e-6)
                       for day, price in overlap):
                    since = start
                    info["refresh"] = "overlap_changed"
                else:
                    # Reuse the probe without another network request.
                    class Cached:
                        name = "yahoo_finance"

                        def fetch_daily(self, symbol, start_date, end_date):
                            return frame
            info["start"] = since.isoformat()
            result = pipeline.run_pipeline(
                symbol, provider=provider if since == start else Cached(),
                start_date=since, end_date=end,
            )
            info.update(result)
        except Exception as exc:
            info.update(status="FAILED", error=f"{type(exc).__name__}: {exc}")
        info["provider_calls"] = provider.calls
        return info

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(process, symbols))
    failed = sum(item["status"] != "SUCCESS" for item in results)
    report = dict(start=start.isoformat(), end_exclusive=end.isoformat(),
                  incremental=incremental, failed=failed, results=results)
    path = pipeline.REPORT_DIR / "batch" / f"{stamp}.json"
    save_json(path, report)
    print(f"Success: {len(results)-failed}  Failed: {failed}  Report: {path}")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--universe", choices=UNIVERSES, default="technology")
    group.add_argument("--symbols", nargs="+")
    parser.add_argument("--provider", choices=["yahoo_finance"], default="yahoo_finance")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=3)
    parser.add_argument("--incremental", action="store_true")
    parser.add_argument("--end-date", type=date.fromisoformat,
                        default=datetime.now(ZoneInfo("America/New_York")).date())
    dates = parser.add_mutually_exclusive_group()
    dates.add_argument("--start-date", type=date.fromisoformat)
    dates.add_argument("--years", type=int, choices=range(1, 31), default=5)
    args = parser.parse_args()
    end = args.end_date
    try:
        start = args.start_date or end.replace(year=end.year - args.years)
    except ValueError:
        start = end.replace(year=end.year - args.years, day=28)
    if start >= end:
        parser.error("Expected start < end")
    result = batch(args.symbols or UNIVERSES[args.universe], start, end,
                   args.incremental, args.workers)
    return int(bool(result["failed"]))


if __name__ == "__main__":
    raise SystemExit(main())
