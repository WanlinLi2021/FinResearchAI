"""Tests for standardized market data transformation."""

from datetime import date

import pandas as pd
import pytest

from market.models import (
    PriceBar,
    optional_float,
    transform_dataframe,
)


@pytest.fixture
def sample_df():

    return pd.DataFrame([
        {
            "trade_date": date(2026, 12, 23),
            "open": 100.0,
            "high": 110.0,
            "low": 95.0,
            "close": 105.0,
            "volume": 1000,
            "adj_close": 104.5,
            "dividend": 0.5,
            "split_ratio": float("nan"),
        },
        {
            "trade_date": date(2026, 12, 24),
            "open": 105.0,
            "high": 115.0,
            "low": 100.0,
            "close": 110.0,
            "volume": 2000,
            "adj_close": 110.0,
            "dividend": float("nan"),
            "split_ratio": 2.0,
        },
    ])


def test_transform_success(sample_df):

    rows, rejected = transform_dataframe(
        sample_df,
        "IBM",
    )

    assert len(rows) == 2
    assert rejected == []

    assert isinstance(rows[0], PriceBar)

    assert rows[0].symbol == "IBM"
    assert rows[0].trade_date == "2026-12-23"
    assert rows[0].close == 105.0
    assert rows[0].volume == 1000

    assert rows[0].adj_close == 104.5
    assert rows[0].dividend == 0.5
    assert rows[0].split_ratio is None

    assert rows[1].dividend is None
    assert rows[1].split_ratio == 2.0


def test_transform_empty_dataframe():

    with pytest.raises(
        ValueError,
        match="Empty market DataFrame",
    ):
        transform_dataframe(
            pd.DataFrame(),
            "IBM",
        )


def test_transform_missing_columns(sample_df):

    df = sample_df.drop(columns=["close"])

    with pytest.raises(
        ValueError,
        match="Missing columns",
    ):
        transform_dataframe(df, "IBM")


def test_transform_duplicate_dates(sample_df):

    sample_df.loc[1, "trade_date"] = date(
        2026, 12, 23
    )

    with pytest.raises(
        ValueError,
        match="Duplicate trade dates",
    ):
        transform_dataframe(sample_df, "IBM")


def test_transform_missing_date(sample_df):

    sample_df.loc[0, "trade_date"] = None

    with pytest.raises(
        ValueError,
        match="Missing trade date",
    ):
        transform_dataframe(sample_df, "IBM")


def test_transform_sorting(sample_df):

    df = sample_df.iloc[::-1]

    rows, _ = transform_dataframe(df, "IBM")

    assert rows[0].trade_date == "2026-12-23"
    assert rows[1].trade_date == "2026-12-24"


def test_transform_zero_volume(sample_df):

    sample_df.loc[0, "volume"] = 0

    rows, rejected = transform_dataframe(
        sample_df,
        "IBM",
    )

    assert len(rows) == 1
    assert len(rejected) == 1

    assert rejected[0]["reason"] == "ZERO_VOLUME"
    assert rejected[0]["trade_date"] == "2026-12-23"


def test_transform_all_zero_volume(sample_df):

    sample_df["volume"] = 0

    with pytest.raises(
        ValueError,
        match="No usable market records",
    ):
        transform_dataframe(sample_df, "IBM")


def test_transform_provider_rejections(sample_df):

    sample_df.attrs["rejected"] = [
        {
            "symbol": "IBM",
            "trade_date": "2026-12-22",
            "reason": "ZERO_VOLUME",
        }
    ]

    rows, rejected = transform_dataframe(
        sample_df,
        "IBM",
    )

    assert len(rows) == 2
    assert len(rejected) == 1
    assert rejected[0]["trade_date"] == "2026-12-22"


@pytest.mark.parametrize(
    "column,value,error",
    [
        ("open", -1, "Invalid price"),
        ("close", 0, "Invalid price"),
        ("high", float("nan"), "Invalid price"),
        ("open", 120, "Open outside"),
        ("close", 120, "Close outside"),
        ("volume", -10, "Negative volume"),
        ("volume", 10.5, "Invalid volume"),
        ("volume", float("inf"), "Invalid volume"),
        ("adj_close", -1, "Invalid adjusted close"),
        ("adj_close", 0, "Invalid adjusted close"),
        ("dividend", -1, "Invalid dividend"),
        ("split_ratio", -1, "Invalid split ratio"),
        ("split_ratio", 0, "Invalid split ratio"),
    ],
)
def test_transform_invalid_values(
    sample_df,
    column,
    value,
    error,
):

    sample_df[column] = sample_df[column].astype(float)

    sample_df.loc[0, column] = value

    with pytest.raises(ValueError, match=error):
        transform_dataframe(sample_df, "IBM")


@pytest.mark.parametrize(
    "value,expected",
    [
        (None, None),
        (float("nan"), None),
        (pd.NA, None),
        (10.5, 10.5),
        ("12.5", 12.5),
    ],
)
def test_optional_float(value, expected):

    assert optional_float(value) == expected


def test_transform_does_not_mutate_input(sample_df):

    original = sample_df.copy(deep=True)

    transform_dataframe(sample_df, "IBM")

    pd.testing.assert_frame_equal(
        sample_df,
        original,
    )