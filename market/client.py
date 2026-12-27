import requests

from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from market.config import (
    BASE_URL,
    get_api_key,
    validate_symbol,
)


class MarketAPIError(Exception):
    pass


def build_session() -> requests.Session:
    session = requests.Session()

    retry = Retry(
        total=2,
        backoff_factor=1,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["GET"],
    )

    adapter = HTTPAdapter(max_retries=retry)

    session.mount("https://", adapter)

    return session


def fetch_daily(symbol: str) -> dict:
    symbol = validate_symbol(symbol)

    api_key = get_api_key()

    if api_key == "demo" and symbol != "IBM":
        raise MarketAPIError(
            "Use IBM with demo or configure a personal API key"
        )

    params = {
        "function": "TIME_SERIES_DAILY",
        "symbol": symbol,
        "apikey": api_key,
    }

    try:
        with build_session() as session:
            response = session.get(
                BASE_URL,
                params=params,
                timeout=(5, 20),
                allow_redirects=False,
            )

            if response.status_code != 200:
                raise MarketAPIError(
                    f"Unexpected HTTP status {response.status_code}"
                )

            payload = response.json()

    except requests.RequestException:
        raise MarketAPIError(
            "Market API request failed"
        ) from None

    if not isinstance(payload, dict):
        raise MarketAPIError("Unexpected JSON structure")

    for field in ("Error Message", "Information", "Note"):
        if field in payload:
            raise MarketAPIError(
                f"Provider returned {field}. "
                "Check symbol, API key or quota."
            )

    if "Time Series (Daily)" not in payload:
        raise MarketAPIError("Daily time series is missing")

    return payload