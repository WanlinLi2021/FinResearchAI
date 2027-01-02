from datetime import date

from market.providers.base import MarketDataProvider
from market.providers.yahoo_finance import YahooFinanceProvider


def main():

    provider: MarketDataProvider = YahooFinanceProvider()

    df = provider.fetch_daily(
        symbol="IBM",
        start_date=date(2022, 1, 1),
        end_date=date(2026, 12, 30),
    )

    print("\n===== Provider =====")
    print(provider.name)

    print("\n===== Shape =====")
    print(df.shape)

    print("\n===== Columns =====")
    print(df.columns.tolist())

    print("\n===== First 5 Rows =====")
    print(df.head().to_string())

    print("\n===== Last 5 Rows =====")
    print(df.tail().to_string())

    print("\n===== Data Types =====")
    print(df.dtypes)

    print("\n===== Missing Values =====")
    print(df.isna().sum())

    print("\n===== Duplicate Dates =====")
    print(df["trade_date"].duplicated().sum())

    print("\n===== Dividend Events =====")
    print(
        df.loc[
            df["dividend"].notna(),
            ["trade_date", "close", "adj_close", "dividend"],
        ].to_string(index=False)
    )

    print("\n===== Split Events =====")
    print(
        df.loc[
            df["split_ratio"].notna()
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()