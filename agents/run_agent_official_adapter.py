
import asyncio
import os
import sys

from dotenv import load_dotenv

from langchain_openai import ChatOpenAI

from langchain_core.messages import (
    HumanMessage,
    AIMessage,
    ToolMessage
)

from langgraph.errors import GraphRecursionError

from openai import RateLimitError

from agents.official_adapter import create_mcp_client
from agents.financial_agent import build_financial_agent


# ----------------------------------------
# 1. Tool Authorization
# ----------------------------------------

ALLOWED_TOOLS = {
    "finance_calculate_gross_margin",
    "finance_calculate_current_ratio",
    "finance_calculate_roe",
    "search_search_financial_news",
    "database_get_financial_statement",
    "database_list_companies"
}


# ----------------------------------------
# 2. Load MCP Tools
# ----------------------------------------

async def load_mcp_tools():

    client = create_mcp_client()

    discovered_tools = await client.get_tools()

    print("\n--- Discovered MCP Tools ---")

    for tool in discovered_tools:
        print(f"- {tool.name}")

    # Apply tool allowlist
    tools = [
        tool
        for tool in discovered_tools
        if tool.name in ALLOWED_TOOLS
    ]

    names = [tool.name for tool in tools]

    if len(names) != len(set(names)):
        raise RuntimeError("Duplicate tool names detected.")

    missing_tools = ALLOWED_TOOLS - set(names)

    if missing_tools:
        raise RuntimeError(
            f"Required tools missing: {sorted(missing_tools)}"
        )

    print("\n--- Authorized MCP Tools ---")

    for tool in tools:
        print(f"- {tool.name}")

    print(f"\nTotal authorized tools: {len(tools)}")

    return tools


# ----------------------------------------
# 3. Initialize LLM
# ----------------------------------------

def create_model():

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "OPENAI_API_KEY is missing."
        )

    model_name = os.getenv(
        "OPENAI_MODEL",
        "gpt-4.1-mini"
    )

    return ChatOpenAI(
        model=model_name,
        temperature=0,
        timeout=30,
        max_retries=1
    )


# ----------------------------------------
# 4. Display Execution Trace
# ----------------------------------------

def print_execution_trace(messages):

    print("\n--- Agent Execution Trace ---")

    for message in messages:

        if isinstance(message, HumanMessage):

            print("\n[USER]")
            print(message.content)

        elif isinstance(message, AIMessage):

            if message.tool_calls:

                print("\n[AGENT TOOL CALLS]")

                for tool_call in message.tool_calls:

                    print(
                        "Tool:",
                        tool_call["name"]
                    )

                    print(
                        "Arguments:",
                        tool_call["args"]
                    )

            else:

                print("\n[AGENT RESPONSE]")
                print(message.content)

        elif isinstance(message, ToolMessage):

            print("\n[TOOL RESULT]")
            print("Tool:", message.name)
            print("Status:", message.status)
            print("Result:", message.content)


# ----------------------------------------
# 5. Main Application
# ----------------------------------------

async def main():

    load_dotenv()

    question = " ".join(sys.argv[1:]) or (
        "Analyze the financial health of DemoTech "
        "in fiscal year 2025. "
        "Calculate gross margin, current ratio "
        "and return on equity. "
        "Include relevant research evidence."
    )

    try:

        # Initialize model
        model = create_model()

        # Discover and authorize MCP tools
        tools = await load_mcp_tools()

        # Build LangGraph Agent
        agent = build_financial_agent(
            model,
            tools
        )

        print("\n--- User Question ---")
        print(question)

        # Execute Agent
        result = await agent.ainvoke(
            {
                "messages": [
                    HumanMessage(content=question)
                ]
            },
            config={
                "recursion_limit": 16
            }
        )

        # Display execution trace
        print_execution_trace(
            result["messages"]
        )

        # Display final answer
        print("\n--- Final Answer ---")

        print(
            result["messages"][-1].content
        )

        return 0

    except GraphRecursionError:

        print(
            "Agent exceeded the workflow step limit.",
            file=sys.stderr
        )

        return 1

    except RateLimitError as exc:

        print("\n--- LLM API Error ---", file=sys.stderr)

        error_message = str(exc).lower()

        if (
            "no credits remaining" in error_message
            or "insufficient_quota" in error_message
        ):

            print(
                "OpenAI API account has insufficient credits.",
                file=sys.stderr
            )

            print(
                "Please check your API billing settings.",
                file=sys.stderr
            )

        else:

            print(
                "API rate limit exceeded.",
                file=sys.stderr
            )

        return 1

    except Exception as exc:

        print(
            f"\nApplication Error: {type(exc).__name__}",
            file=sys.stderr
        )

        print(str(exc), file=sys.stderr)

        return 1


if __name__ == "__main__":

    sys.exit(asyncio.run(main()))
