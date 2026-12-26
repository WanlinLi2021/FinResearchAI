
import json
from pathlib import Path

from mcp.server.fastmcp import FastMCP


mcp = FastMCP("FinResearch Search Server")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_ROOT / "data" / "research_documents.json"


def load_documents() -> list[dict]:
    with DATA_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


@mcp.tool()
def search_financial_news(
    query: str,
    limit: int = 5
) -> list[dict]:
    """Search synthetic financial research documents.

    Args:
        query: Company name or financial research keyword.
        limit: Maximum number of matching documents.

    Returns:
        Matching documents with source information.
    """

    query = query.strip().casefold()

    if not query:
        raise ValueError("Query must not be empty.")

    if len(query) > 200:
        raise ValueError("Query is too long.")

    if not 1 <= limit <= 20:
        raise ValueError("Limit must be between 1 and 20.")

    documents = load_documents()
    results = []

    for document in documents:
        searchable_text = " ".join([
            document["company"],
            document["title"],
            document["content"]
        ]).casefold()

        if query in searchable_text:
            results.append(document)

    return results[:limit]


if __name__ == "__main__":
    mcp.run(transport="stdio")
