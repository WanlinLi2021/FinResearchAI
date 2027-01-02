
import json

from langchain_core.tools import StructuredTool

from mcp_clients.multi_server_client import MultiServerClient


ALLOWED_TOOLS = {
    "research": {"read_approved_research"},
    "athena": {"get_market_prices"},
    "finance": {
        "calculate_gross_margin",
        "calculate_current_ratio",
        "calculate_roe"
    },
    "search": {
        "search_financial_news"
    },
    "database": {
        "get_financial_statement",
        "list_companies"
    }
}

def create_langchain_tool(
    client: MultiServerClient,
    server_name: str,
    mcp_tool
) -> StructuredTool:
    """Convert an MCP tool into a LangChain tool."""

    original_name = mcp_tool.name

    # Prevent tool name collisions.
    qualified_name = f"{server_name}__{original_name}"

    async def execute(**kwargs):
        result = await client.call_tool(
            server=server_name,
            tool=original_name,
            arguments=kwargs
        )

        return json.dumps(
            result,
            ensure_ascii=False
        )

    return StructuredTool.from_function(
        coroutine=execute,
        name=qualified_name,
        description=(
            mcp_tool.description
            or f"Execute {original_name}"
        ),
        args_schema=mcp_tool.inputSchema,
        infer_schema=False
    )


async def discover_langchain_tools(
    client: MultiServerClient
) -> list[StructuredTool]:
    """Discover and convert tools from connected MCP servers."""

    tools = []

    for server_name, session in client.sessions.items():

        cursor = None

        while True:
            if cursor is None:
                response = await session.list_tools()
            else:
                response = await session.list_tools(cursor=cursor)

            for mcp_tool in response.tools:

                if mcp_tool.name not in ALLOWED_TOOLS.get(
                        server_name, set()
                    ):
                    continue

                tool = create_langchain_tool(
                    client,
                    server_name,
                    mcp_tool
                )

                tools.append(tool)

            cursor = response.nextCursor

            if not cursor:
                break

    names = [tool.name for tool in tools]

    if len(names) != len(set(names)):
        raise ValueError("Duplicate tool names detected.")

    return tools


async def main():

    async with MultiServerClient() as client:

        tools = await discover_langchain_tools(client)

        print("\nDiscovered LangChain Tools:")

        for tool in tools:
            print(f"\nTool: {tool.name}")
            print(f"Description: {tool.description}")
            print(f"Schema: {tool.args_schema}")

        tool_map = {
            tool.name: tool
            for tool in tools
        }

        result = await tool_map[
            "finance__calculate_gross_margin"
        ].ainvoke({
            "revenue": 1000000,
            "cost_of_goods_sold": 600000
        })

        print("\nTool Result:", result)


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())