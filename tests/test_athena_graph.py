import asyncio
import json
import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from agents.financial_agent import build_financial_agent
from agents.mcp_tool_adapter import discover_langchain_tools
from mcp_clients import multi_server_client as multi

ARGS = {"symbol": "AAPL", "year": 2026, "limit": 5}


class Model:
    def bind_tools(self, tools):
        assert [t.name for t in tools] == ["athena__get_market_prices"]
        return self

    async def ainvoke(self, messages):
        if isinstance(messages[-1], ToolMessage):
            result = json.loads(messages[-1].content)
            assert "query_id" not in result
            assert result["table"] == "prices_test"
            return AIMessage(content=str(result["rows"][0]["close_price"]))
        return AIMessage(content="", tool_calls=[dict(
            name="athena__get_market_prices", args=ARGS, id="test") ])


def test_graph_stdio(tmp_path, monkeypatch):
    monkeypatch.setattr(multi, "PROJECT_ROOT", tmp_path)
    monkeypatch.setenv("ATHENA_TABLE", "prices_test")
    folder = tmp_path / "mcp_servers"
    folder.mkdir()
    (folder / "__init__.py").touch()
    (folder / "athena_server.py").write_text("""
from mcp.server.fastmcp import FastMCP
import os
app = FastMCP("Fixture")
@app.tool()
def get_market_prices(symbol: str, year: int, limit: int = 10) -> dict:
    assert (symbol, year, limit) == ("AAPL", 2026, 5)
    return dict(table=os.environ["ATHENA_TABLE"], rows=[dict(close_price=12.5)],
                query_id="private", scanned_bytes=20, engine_ms=3)
@app.tool()
def unlisted() -> str:
    return "blocked"
app.run(transport="stdio")
""")
    async def exercise():
        async with multi.MultiServerClient(athena_only=True) as client:
            tools = await discover_langchain_tools(client)
            graph = build_financial_agent(Model(), tools)
            result = await graph.ainvoke({"messages": [HumanMessage(content="AAPL")]})
            assert result["messages"][-1].content == "12.5"
            for _ in range(2):
                await tools[0].ainvoke(ARGS)
            with pytest.raises(ValueError, match="budget"):
                await tools[0].ainvoke(ARGS)
    asyncio.run(exercise())


def test_opt_in():
    assert "athena" not in multi.MultiServerClient().servers
    assert len(multi.MultiServerClient(athena=True).servers) == 4
