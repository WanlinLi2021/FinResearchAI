
import asyncio
import sys
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def create_mcp_client():

    servers = {
        "finance": "finance_server.py",
        "search": "search_server.py",
        "database": "database_server.py"
    }

    configs = {}

    for name, filename in servers.items():

        configs[name] = {
            "transport": "stdio",
            "command": sys.executable,
            "args": [
                str(
                    PROJECT_ROOT
                    / "mcp_servers"
                    / filename
                )
            ]
        }

    return MultiServerMCPClient(
        configs,
        tool_name_prefix=True
    )


async def main():

    client = create_mcp_client()

    tools = await client.get_tools()

    for tool in tools:
        print(f"Tool: {tool.name}")

    tool_map = {
        tool.name: tool
        for tool in tools
    }

    result = await tool_map[
        "finance_calculate_gross_margin"
    ].ainvoke({
        "revenue": 1000000,
        "cost_of_goods_sold": 600000
    })

    print("\nResult:", result)


if __name__ == "__main__":
    asyncio.run(main())
