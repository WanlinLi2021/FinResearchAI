
import sqlite3
from contextlib import closing
from pathlib import Path

from mcp.server.fastmcp import FastMCP


mcp = FastMCP("FinResearch Database Server")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "financials.db"


def get_connection():
    if not DB_PATH.is_file():
        raise FileNotFoundError(
            "Database not found. Run scripts/init_database.py."
        )

    # Open the database in read-only mode.
    connection = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    # use sqlite3.Row as the row factory so that I can access query results by column name and easily convert them into dictionaries for structured MCP tool responses.
    connection.row_factory = sqlite3.Row

    return connection


@mcp.tool()
def get_financial_statement(
    company: str,
    fiscal_year: int
) -> dict:
    """Retrieve a company's annual financial statement.

    Args:
        company: Company name.
        fiscal_year: Financial reporting year.

    Returns:
        Financial statement or a not-found status.
    """

    company = company.strip()

    if not company or len(company) > 100:
        raise ValueError("Invalid company name.")

    if not 1900 <= fiscal_year <= 2100:
        raise ValueError("Invalid fiscal year.")

    with closing(get_connection()) as connection:

        row = connection.execute("""
            SELECT *
            FROM financial_statements
            WHERE company = ? COLLATE NOCASE
            AND fiscal_year = ?
        """, (company, fiscal_year)).fetchone()

    if row is None:
        return {
            "found": False,
            "company": company,
            "fiscal_year": fiscal_year
        }

    return {
        "found": True,
        "data": dict(row),
        "source": "synthetic://financials.db"
    }


@mcp.tool()
def list_companies() -> list[str]:
    """List companies available in the financial database."""

    with closing(get_connection()) as connection:

        rows = connection.execute("""
            SELECT DISTINCT company
            FROM financial_statements
            ORDER BY company
        """).fetchall()

    return [row["company"] for row in rows]


if __name__ == "__main__":
    mcp.run(transport="stdio")
