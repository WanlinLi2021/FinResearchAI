import os
import re
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]

load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data" / "market"
RAW_DIR = DATA_DIR / "raw"
REPORT_DIR = DATA_DIR / "reports"
DB_PATH = DATA_DIR / "market.db"

BASE_URL = "https://www.alphavantage.co/query"


def get_api_key() -> str:
    key = os.getenv("ALPHA_VANTAGE_API_KEY", "").strip()

    if not key:
        raise ValueError("Missing ALPHA_VANTAGE_API_KEY")

    return key


def validate_symbol(symbol: str) -> str:
    symbol = symbol.strip().upper()

    if not re.fullmatch(r"[A-Z0-9]+(?:[.-][A-Z0-9]+)*", symbol):
        raise ValueError("Invalid stock symbol")

    return symbol