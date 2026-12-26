
import asyncio
import json

import pytest

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    ToolMessage
)

from agents.official_adapter import create_mcp_client
from agents.financial_agent import build_financial_agent


GROSS_MARGIN_TOOL = "finance_calculate_gross_margin"

DATABASE_TOOL = "database_get_financial_statement"


# ----------------------------------------
# 1. Output Normalization
# ----------------------------------------

def extract_numeric_result(result):

    if isinstance(result, (int, float)):
        return float(result)

    if isinstance(result, str):
        return extract_numeric_result(
            json.loads(result)
        )

    if isinstance(result, dict):

        if "result" in result:
            return extract_numeric_result(
                result["result"]
            )

        if result.get("type") == "text":
            return extract_numeric_result(
                result["text"]
            )

    if isinstance(result, list):

        for block in result:
            try:
                return extract_numeric_result(block)
            except (ValueError, TypeError, KeyError):
                continue

    raise ValueError(
        f"Cannot extract numeric result: {result!r}"
    )


# ----------------------------------------
# 2. Mock LLM
# ----------------------------------------

class ScriptedModel:

    def bind_tools(self, tools):
        self.tools = tools
        return self

    async def ainvoke(self, messages):

        tool_messages = [
            message
            for message in messages
            if isinstance(message, ToolMessage)
        ]

        if not tool_messages:

            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": GROSS_MARGIN_TOOL,
                        "args": {
                            "revenue": 1000000,
                            "cost_of_goods_sold": 600000
                        },
                        "id": "test-call-001",
                        "type": "tool_call"
                    }
                ]
            )

        last_message = tool_messages[-1]

        if last_message.status == "error":
            raise RuntimeError(last_message.content)

        gross_margin = extract_numeric_result(
            last_message.content
        )

        return AIMessage(
            content=f"Gross margin is {gross_margin}%."
        )


# ----------------------------------------
# 3. Dynamic Tool Discovery Test
# ----------------------------------------

def test_dynamic_tool_discovery():

    async def run():

        client = create_mcp_client()

        tools = await client.get_tools()

        names = {
            tool.name
            for tool in tools
        }

        assert len(tools) == 6

        assert len(names) == 6

        assert GROSS_MARGIN_TOOL in names

        assert DATABASE_TOOL in names

    asyncio.run(run())


# ----------------------------------------
# 4. Financial Tool Execution Test
# ----------------------------------------

def test_adapted_finance_tool():

    async def run():

        client = create_mcp_client()

        tools = await client.get_tools()

        tool_map = {
            tool.name: tool
            for tool in tools
        }

        result = await tool_map[
            GROSS_MARGIN_TOOL
        ].ainvoke({
            "revenue": 1000000,
            "cost_of_goods_sold": 600000
        })

        print("Raw result:", repr(result))

        gross_margin = extract_numeric_result(result)

        assert gross_margin == pytest.approx(40.0)

    asyncio.run(run())


# ----------------------------------------
# 5. LangGraph Agent Loop Test
# ----------------------------------------

def test_langgraph_tool_calling_loop():

    async def run():

        client = create_mcp_client()

        tools = await client.get_tools()

        agent = build_financial_agent(
            ScriptedModel(),
            tools
        )

        result = await agent.ainvoke(
            {
                "messages": [
                    HumanMessage(
                        content="Calculate gross margin."
                    )
                ]
            },
            config={
                "recursion_limit": 10
            }
        )

        tool_messages = [
            message
            for message in result["messages"]
            if isinstance(message, ToolMessage)
        ]

        assert len(tool_messages) == 1

        assert tool_messages[0].status != "error"

        assert tool_messages[0].name == GROSS_MARGIN_TOOL

        gross_margin = extract_numeric_result(
            tool_messages[0].content
        )

        assert gross_margin == pytest.approx(40.0)

        assert (
            "40.0%"
            in result["messages"][-1].content
        )

    asyncio.run(run())
