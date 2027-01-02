
import asyncio
import os
import sys

from openai import RateLimitError
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage
from langgraph.errors import GraphRecursionError

from mcp_clients.multi_server_client import MultiServerClient
from agents.mcp_tool_adapter import discover_langchain_tools
from agents.aws_identity import check_runtime
from agents.financial_agent import build_financial_agent


async def main():

    load_dotenv()
    check_runtime()

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "OPENAI_API_KEY is not configured."
        )

    model = ChatOpenAI(
        model=os.getenv(
            "OPENAI_MODEL",
            "gpt-4.1-mini"
        ),
        temperature=0,
        timeout=30,
        max_retries=1
    )

    question = " ".join(sys.argv[1:]) or (
        "Analyze the financial health of DemoTech "
        "in fiscal year 2025. Calculate gross margin, "
        "current ratio and return on equity."
    )

    async with MultiServerClient(athena=os.getenv("ENABLE_ATHENA") == "1") as client:

        tools = await discover_langchain_tools(client)

        agent = build_financial_agent(
            model,
            tools
        )

        try:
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

        except GraphRecursionError:
            print("Agent exceeded the workflow step limit.")
            return

        except RateLimitError as exc:
            print("\n--- LLM API Error ---")

            if "no credits remaining" in str(exc).lower():
                print("OpenAI API account has no remaining credits.")
                print("Please check your API billing settings.")
            else:
                print("API rate limit exceeded.")
                print("Please check your quota and request limits.")

            return

        print("\n--- Agent Execution Trace ---")

        for message in result["messages"]:

            print(f"\nMessage Type: {message.type}")

            if getattr(message, "tool_calls", None):
                print("Tool Calls:", message.tool_calls)

            elif message.type == "tool":
                print("Tool Result:", message.content)

        print("\n--- Final Answer ---")
        print(result["messages"][-1].content)


if __name__ == "__main__":
    asyncio.run(main())
