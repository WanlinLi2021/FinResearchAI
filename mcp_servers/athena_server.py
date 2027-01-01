"""Optional stdio tool. The caller cannot choose SQL, table or S3 location."""
from mcp.server.fastmcp import FastMCP
from market.athena_client import AthenaPrices

mcp = FastMCP("FinResearch Athena")


@mcp.tool()
def get_market_prices(symbol: str, year: int, limit: int = 10) -> dict:
    """Latest daily prices in a given snapshot year, newest first. Empty means no matching rows."""
    return AthenaPrices.from_env().prices(symbol, year, limit)


if __name__ == "__main__":
    mcp.run(transport="stdio")
