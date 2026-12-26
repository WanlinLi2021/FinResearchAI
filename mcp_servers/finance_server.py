
import json
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("FinResearch Finance Server")


@mcp.tool()
def calculate_gross_margin(
    revenue: float,
    cost_of_goods_sold: float
) -> float:
    """Calculate gross profit margin as a percentage.

    Args:
        revenue: Total sales revenue.
        cost_of_goods_sold: Cost of goods sold.

    Returns:
        Gross profit margin percentage.
    """
    if revenue <= 0:
        raise ValueError("Revenue must be greater than zero.")

    gross_profit = revenue - cost_of_goods_sold

    return round(gross_profit / revenue * 100, 2)


@mcp.tool()
def calculate_current_ratio(
    current_assets: float,
    current_liabilities: float
) -> float:
    """Calculate the current ratio to assess liquidity.

    Args:
        current_assets: Total current assets.
        current_liabilities: Total current liabilities.

    Returns:
        Current ratio.
    """
    if current_liabilities <= 0:
        raise ValueError(
            "Current liabilities must be greater than zero."
        )

    return round(current_assets / current_liabilities, 2)


@mcp.tool()
def calculate_roe(
    net_income: float,
    beginning_equity: float,
    ending_equity: float
) -> float:
    """Calculate return on equity as a percentage.

    Args:
        net_income: Net income for the period.
        beginning_equity: Equity at the beginning of the period.
        ending_equity: Equity at the end of the period.

    Returns:
        Return on equity percentage.
    """
    average_equity = (beginning_equity + ending_equity) / 2

    if average_equity <= 0:
        raise ValueError(
            "Average equity must be greater than zero."
        )

    return round(net_income / average_equity * 100, 2)


@mcp.resource("finance://sample-company")
def get_sample_financial_data() -> str:
    """Return synthetic company financial data."""

    data = {
        "company": "DemoTech Inc.",
        "data_type": "synthetic",
        "currency": "CAD",
        "revenue": 1000000,
        "cost_of_goods_sold": 600000,
        "net_income": 120000,
        "current_assets": 300000,
        "current_liabilities": 150000,
        "average_equity": 800000
    }

    return json.dumps(data)


@mcp.prompt()
def financial_analysis(company: str) -> str:
    """Generate a financial analysis prompt."""

    return f"""
    Analyze the financial performance of {company}.

    Include:
    1. Profitability analysis
    2. Liquidity analysis
    3. Return on equity
    4. Key financial risks
    5. Overall conclusion

    Use verified financial data.
    Clearly label assumptions.
    Do not fabricate missing information.
    """

if __name__ == "__main__":
    mcp.run(transport="stdio")
