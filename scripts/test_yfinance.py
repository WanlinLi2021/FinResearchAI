import yfinance as yf


def main():
    ticker = yf.Ticker("IBM")

    df = ticker.history(
        period="5y",
        interval="1d",
        auto_adjust=False,
        actions=True,
        raise_errors=True,
    )

    if df.empty:
        raise ValueError("No market data returned")

    print("\n===== Data Overview =====")
    print("Total rows:", len(df))
    print("Start date:", df.index.min())
    print("End date:", df.index.max())

    print("\n===== Columns =====")
    print(df.columns.tolist())

    print("\n===== First 5 Rows =====")
    print(df.head())

    print("\n===== Last 5 Rows =====")
    print(df.tail())

    print("\n===== Missing Values =====")
    print(df.isna().sum())

    print("\n===== Duplicate Dates =====")
    print(df.index.duplicated().sum())

    print("\n===== Dividends =====")
    print(df[df["Dividends"] > 0])

    print("\n===== Stock Splits =====")
    print(df[df["Stock Splits"] > 0])

    print("\n===== Adjustment Analysis =====")

    df = df.sort_index().copy()

    df["Adjustment_Factor"] = (
        df["Adj Close"] / df["Close"]
    )

    df["Price_Return"] = (
        df["Close"].pct_change(fill_method=None)
    )

    df["Adjusted_Return"] = (
        df["Adj Close"].pct_change(fill_method=None)
    )

    df["Return_Difference"] = (
        df["Adjusted_Return"] - df["Price_Return"]
    )

    columns = [
        "Close",
        "Adj Close",
        "Dividends",
        "Stock Splits",
        "Adjustment_Factor",
        "Price_Return",
        "Adjusted_Return",
        "Return_Difference",
    ]

    print("\n===== First 10 Trading Days =====")
    print(df[columns].head(10).to_string())

    print("\n===== Last 10 Trading Days =====")
    print(df[columns].tail(10).to_string())

    print("\n===== Dividend Days =====")
    print(
        df.loc[df["Dividends"] > 0, columns]
        .to_string()
    )

    print("\n===== Stock Split Days =====")
    print(
        df.loc[df["Stock Splits"] > 0, columns]
        .to_string()
    )


if __name__ == "__main__":
    main()