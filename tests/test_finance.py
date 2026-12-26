
import pytest

from mcp_servers.finance_server import (
    calculate_gross_margin,
    calculate_current_ratio,
    calculate_roe
)


def test_gross_margin():
    result = calculate_gross_margin(1000000, 600000)

    assert result == pytest.approx(40.0)


def test_current_ratio():
    result = calculate_current_ratio(300000, 150000)

    assert result == pytest.approx(2.0)


def test_roe():
    result = calculate_roe(120000, 800000, 800000)

    assert result == pytest.approx(15.0)


def test_zero_revenue():

    with pytest.raises(ValueError):
        calculate_gross_margin(0, 600000)


def test_zero_liabilities():

    with pytest.raises(ValueError):
        calculate_current_ratio(300000, 0)


def test_zero_equity():
    with pytest.raises(ValueError):
        calculate_roe(120000, 0, 0)


