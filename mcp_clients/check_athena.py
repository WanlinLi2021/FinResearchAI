"""One real Athena call over MCP without an LLM."""
import asyncio
import json
from dotenv import load_dotenv
from mcp_clients.multi_server_client import MultiServerClient
from agents.mcp_tool_adapter import discover_langchain_tools


async def main():
    load_dotenv()
    async with MultiServerClient(athena_only=True) as client:
        tools = await discover_langchain_tools(client)
        tool = next(t for t in tools if t.name == "athena__get_market_prices")
        data = json.loads(await tool.ainvoke({"symbol": "AAPL", "year": 2026, "limit": 5}))
        print(json.dumps(data, indent=2))
        if not data["rows"]:
            raise ValueError("AAPL 2026 returned no rows. Verify snapshot coverage.")


if __name__ == "__main__":
    asyncio.run(main())
