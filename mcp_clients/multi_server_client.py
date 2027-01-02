
import asyncio
import json
import sys
import os
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


PROJECT_ROOT = Path(__file__).resolve().parent.parent

SERVER_CONFIGS = {
    "finance": "finance_server.py",
    "search": "search_server.py",
    "database": "database_server.py"
}


class MultiServerClient:

    def __init__(self, *, athena=False, athena_only=False, research=None):
        self.research = research
        self.servers = {} if athena_only else dict(SERVER_CONFIGS)
        self.athena_calls = 0
        if athena or athena_only:
            self.servers["athena"] = "athena_server.py"
        self.sessions = {}
        self.exit_stack = AsyncExitStack()

    async def __aenter__(self):
        await self.exit_stack.__aenter__()

        try:
            for name, filename in self.servers.items():
                await self.connect(name, filename)

            if self.research is not None:
                from mcp.shared.memory import create_connected_server_and_client_session
                self.sessions["research"] = await self.exit_stack.enter_async_context(
                    create_connected_server_and_client_session(self.research)
                )
            return self

        except BaseException:
            await self.exit_stack.aclose()
            raise

    async def __aexit__(self, exc_type, exc, tb):
        try:
            return await self.exit_stack.__aexit__(
                exc_type, exc, tb
            )
        finally:
            self.sessions.clear()

    async def connect(self, name, filename):

        server_path = (
            PROJECT_ROOT / "mcp_servers" / filename
        )

        if not server_path.is_file():
            raise FileNotFoundError(server_path)

        parameters = StdioServerParameters(
            command=sys.executable,
            args=[str(server_path)]
        )

        if name == "athena":
            keys = (
                "AWS_PROFILE", "AWS_REGION", "AWS_DEFAULT_REGION",
                "AWS_CONFIG_FILE", "AWS_SHARED_CREDENTIALS_FILE",
                "ATHENA_TABLE", "ATHENA_WORKGROUP", "ATHENA_OUTPUT",
                "FINRESEARCH_BUCKET", "BUCKET",
            )
            parameters = StdioServerParameters(
                command=sys.executable,
                args=["-m", "mcp_servers.athena_server"],
                cwd=str(PROJECT_ROOT),
                env={k: os.environ[k] for k in keys if k in os.environ},
            )

        read, write = await self.exit_stack.enter_async_context(
            stdio_client(parameters)
        )

        session = await self.exit_stack.enter_async_context(
            ClientSession(read, write)
        )

        await session.initialize()

        self.sessions[name] = session

        print(f"Connected: {name}", file=sys.stderr)

    async def list_all_tools(self):

        available_tools = {}

        for name, session in self.sessions.items():

            result = await session.list_tools()

            available_tools[name] = [
                tool.name for tool in result.tools
            ]

        return available_tools

    async def call_tool(self, server, tool, arguments=None):

        if server not in self.sessions:
            raise ValueError(f"Unknown server: {server}")

        if server == "research":
            if (tool != "read_approved_research" or not isinstance(arguments, dict)
                    or set(arguments) != {"document_id"}
                    or not isinstance(arguments["document_id"], str)):
                return {"error": "unavailable"}
            try:
                result = await self.sessions[server].call_tool(tool, arguments=arguments)
                if result.isError:
                    return {"error": "unavailable"}
                data = result.structuredContent or json.loads(result.content[0].text)
                return data.get("result", data)
            except Exception:
                return {"error": "unavailable"}

        if server == "athena":
            if tool != "get_market_prices" or self.athena_calls >= 3:
                raise ValueError("Athena tool unavailable or three-call budget exhausted")
            self.athena_calls += 1
            try:
                result = await self.sessions[server].call_tool(tool, arguments=arguments or {})
            except Exception:
                raise RuntimeError("Athena transport failure") from None
            if result.isError:
                raise RuntimeError("Athena lookup failed. Check the CLI and AWS configuration.")
            data = result.structuredContent
            if data is None:
                data = json.loads(result.content[0].text)
            if set(data) == {"result"}:
                data = data["result"]
            return {k: data[k] for k in ("table", "rows", "scanned_bytes", "engine_ms")}

        result = await self.sessions[server].call_tool(
            tool,
            arguments=arguments or {}
        )

        if result.isError:
            raise RuntimeError(
                f"{server}.{tool} failed: {result.content}"
            )

        if result.structuredContent is not None:
            data = result.structuredContent

            # Unwrap scalar or list outputs from FastMCP.
            if isinstance(data, dict) and set(data) == {"result"}:
                return data["result"]

            return data

        # Fallback for tools returning text content.
        if len(result.content) == 1:
            text = getattr(result.content[0], "text", None)

            if text is not None:
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    return text

        return [
            item.model_dump(mode="json")
            for item in result.content
        ]


async def research_company(client, company, fiscal_year):

    statement, documents = await asyncio.gather(

        client.call_tool(
            "database",
            "get_financial_statement",
            {
                "company": company,
                "fiscal_year": fiscal_year
            }
        ),

        client.call_tool(
            "search",
            "search_financial_news",
            {
                "query": company,
                "limit": 5
            }
        )
    )

    if not statement.get("found"):
        return {
            "company": company,
            "status": "financial_data_not_found"
        }

    data = statement["data"]

    gross_margin, current_ratio, roe = await asyncio.gather(

        client.call_tool(
            "finance",
            "calculate_gross_margin",
            {
                "revenue": data["revenue"],
                "cost_of_goods_sold": data["cost_of_goods_sold"]
            }
        ),

        client.call_tool(
            "finance",
            "calculate_current_ratio",
            {
                "current_assets": data["current_assets"],
                "current_liabilities": data["current_liabilities"]
            }
        ),

        client.call_tool(
            "finance",
            "calculate_roe",
            {
                "net_income": data["net_income"],
                "beginning_equity": data["beginning_equity"],
                "ending_equity": data["ending_equity"]
            }
        )
    )

    return {
        "company": company,
        "fiscal_year": fiscal_year,
        "data_type": "synthetic",
        "financial_metrics": {
            "gross_margin_percent": gross_margin,
            "current_ratio": current_ratio,
            "roe_percent": roe
        },
        "financial_source": statement["source"],
        "research_documents": documents
    }


async def main():

    async with MultiServerClient() as client:

        tools = await client.list_all_tools()

        print("\nAvailable tools:")
        print(json.dumps(tools, indent=2))

        report = await research_company(
            client,
            company="DemoTech",
            fiscal_year=2025
        )

        print("\nFinancial Research Report:")
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
