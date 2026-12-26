
import asyncio
import sys
from pathlib import Path
from unittest import result
from unittest import result

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# Locate the project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Locate the MCP server
SERVER_PATH = PROJECT_ROOT / "mcp_servers" / "finance_server.py"


async def main():

    # 1. Define how to launch the MCP server
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_PATH)]
    )

    # 2. Establish the transport connection
    async with stdio_client(server_params) as (read, write):

        # 3. Create an MCP session
        async with ClientSession(read, write) as session:

            # 4. Initialize the MCP connection
            await session.initialize()

            print("MCP connection established.")

            # 5. Discover available tools
            tools = await session.list_tools()

            print("\nAvailable tools:")

            for tool in tools.tools:
                print(f"- {tool.name}")

            # 6. Call a financial tool
            result = await session.call_tool(
                "calculate_gross_margin",
                arguments={
                    "revenue": 1000000,
                    "cost_of_goods_sold": 600000
                }
            )

            # 7. Display the result
            print("\nGross Margin Result:")
            print(result.structuredContent)

            print("\nFull MCP Response:")
            print(result.model_dump_json(indent=2))

            print("\nIs Error:")
            print(result.isError)

            print("\nStructured Content:")
            print(result.structuredContent)

            print("\nText Content:")
            print(result.content)


if __name__ == "__main__":
    asyncio.run(main())
