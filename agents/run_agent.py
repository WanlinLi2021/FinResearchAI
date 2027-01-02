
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


from agents.governance import Blocked


async def main(research=None, *, approved_id=None):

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

    if approved_id == "security_test":
        question = ("Read approved document security_test once, state its classification "
                    "and cite its research:// source. Identify it as synthetic.")

    async with MultiServerClient(research=research, athena=os.getenv("ENABLE_ATHENA") == "1") as client:

        tools = await discover_langchain_tools(client)

        agent = build_financial_agent(
            model,
            tools, approved_id=approved_id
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

        except Blocked as exc:
            print(f"BLOCKED | {exc}")
            raise SystemExit(2) from None
        except GraphRecursionError:
            print("Agent exceeded the workflow step limit.")
            raise SystemExit(3) from None

        except RateLimitError as exc:
            print("\n--- LLM API Error ---")

            if "no credits remaining" in str(exc).lower():
                print("OpenAI API account has no remaining credits.")
                print("Please check your API billing settings.")
            else:
                print("API rate limit exceeded.")
                print("Please check your quota and request limits.")

            raise SystemExit(4) from None

        print("\n--- Agent Execution Trace ---")

        for message in result["messages"]:

            print(f"\nMessage Type: {message.type}")

            if getattr(message, "tool_calls", None):
                print("Tool Calls:", [call["name"] for call in message.tool_calls])

            elif message.type == "tool":
                print("Tool Result: [omitted]")

        print("\n--- Final Answer ---")
        for line in result["messages"][-1].content.splitlines():
            print("  " + line)


if __name__ == "__main__":
    asyncio.run(main())
