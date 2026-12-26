
import asyncio

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    ToolMessage
)

from mcp_clients.multi_server_client import MultiServerClient
from agents.mcp_tool_adapter import discover_langchain_tools
from agents.financial_agent import build_financial_agent


class ScriptedModel:
    """Simulate model tool calls without an external API."""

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
                        "name": "finance__calculate_gross_margin",
                        "args": {
                            "revenue": 1000000,
                            "cost_of_goods_sold": 600000
                        },
                        "id": "test-call-001",
                        "type": "tool_call"
                    }
                ]
            )

        return AIMessage(
            content=(
                "Gross margin is "
                f"{tool_messages[-1].content}%."
            )
        )


def test_dynamic_tool_discovery():

    async def run():

        async with MultiServerClient() as client:

            tools = await discover_langchain_tools(client)

            names = {tool.name for tool in tools}

            assert len(tools) == 6

            assert len(names) == 6

            assert (
                "finance__calculate_gross_margin"
                in names
            )

            assert (
                "database__get_financial_statement"
                in names
            )

    asyncio.run(run())


def test_adapted_finance_tool():

    async def run():

        async with MultiServerClient() as client:

            tools = await discover_langchain_tools(client)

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

            assert float(result) == 40.0

    asyncio.run(run())


def test_langgraph_tool_calling_loop():

    async def run():

        async with MultiServerClient() as client:

            tools = await discover_langchain_tools(client)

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

            assert float(tool_messages[0].content) == 40.0

            assert (
                "40.0%"
                in result["messages"][-1].content
            )

    asyncio.run(run())
