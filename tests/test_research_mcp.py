import asyncio
import hashlib
import json
from unittest.mock import Mock

import pytest

from agents.mcp_tool_adapter import discover_langchain_tools
from mcp_clients.multi_server_client import MultiServerClient
from mcp_servers.research_server import FIXTURE, PREFIX, TOOL, build_server

KEY = PREFIX + "security-tests/test.md"


def test_bridge():
    read = Mock(return_value=FIXTURE)

    async def run():
        async with MultiServerClient(research=build_server(read, KEY)) as client:
            tools = {t.name: t for t in await discover_langchain_tools(client)}
            tool = tools["research__" + TOOL]

            async def get(name):
                return json.loads(await tool.ainvoke({"document_id": name}))

            assert await client.call_tool("research", TOOL, {"document_id": "security_test",
                                                            "key": "x"}) == {"error": "unavailable"}
            for name in ("../private", "unknown"):
                assert await get(name) == {"error": "unavailable"}
            read.assert_not_called()
            doc = await get("security_test")
            assert doc["text"] == FIXTURE and doc["source"] == "research://security_test"
            assert await get("security_test") == {"error": "budget_exhausted"}
            read.assert_called_once_with(KEY)

    asyncio.run(run())


@pytest.mark.parametrize("value", ["changed", RuntimeError("private"), "a"*4001])
def test_catalog(value):
    from mcp.shared.memory import create_connected_server_and_client_session as connect
    text = "a"*4001
    read = Mock(return_value=value)
    if isinstance(value, Exception):
        read.side_effect = value
    extra = {"ABC": {"key": PREFIX+"reports/a.md", "sha256": hashlib.sha256(text.encode()).hexdigest()}}

    async def run():
        async with connect(build_server(read, KEY, extra)) as session:
            client = MultiServerClient()
            client.sessions["research"] = session
            doc = await client.call_tool("research", TOOL, {"document_id": "ABC"})
            if value == text:
                assert doc["truncated"] and len(doc["text"]) == 4000
            else:
                assert doc == {"error": "unavailable"}

    asyncio.run(run())


@pytest.mark.parametrize("key", ["raw/x.md", PREFIX+"../x.md", PREFIX+"x.csv"])
def test_bad_path(key):
    with pytest.raises(ValueError):
        build_server(Mock(), KEY, {"ABC": {"key": key, "sha256": "a"*64}})
