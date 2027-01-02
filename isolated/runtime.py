"""One process per role session. No credentials in image, argv or Docker env."""
import asyncio
import json
import os
from pathlib import Path
import sys

import boto3
from botocore.exceptions import ClientError

from agents.audit import sink, stdout_event, span
from agents.research_store import make_reader


def main():
    if os.getuid() == 0 or any(k.startswith("AWS_") and k != "AWS_EC2_METADATA_DISABLED"
                              for k in os.environ):
        raise RuntimeError("Unexpected runtime identity or AWS configuration")
    if any(Path(p).exists() for p in ("/app/.env", "/var/run/docker.sock", "/app/.aws")):
        raise RuntimeError("Unexpected mount or secret")
    request = json.load(sys.stdin)
    account = request["account"]
    os.environ["FINRESEARCH_ACCOUNT_ID"] = account
    boto3.setup_default_session(region_name=request["region"], **request["credentials"])
    if request["mode"] == "bedrock-probe":
        from agents.providers import probe
        asyncio.run(probe(request.get("guardrail")))
        return
    read = make_reader(boto3.DEFAULT_SESSION, account, request["bucket"])
    print("PASS | Verified temporary agent identity")
    from mcp_servers.research_server import build_server
    research = (build_server(read, request["key"], request.get("catalog"))
                if "key" in request else None)
    if request["mode"] in {"demo", "review"}:
        from agents.run_agent import main as run
        if request["provider"] == "openai":
            os.environ["OPENAI_API_KEY"] = request["api_key"]
        approved = "security_test" if request["mode"] == "review" else None
        asyncio.run(run(research=research if approved else None, approved_id=approved,
                        provider=request["provider"], guardrail=request.get("guardrail")))
        return
    if request["mode"] == "research":
        from mcp_clients.multi_server_client import MultiServerClient
        async def lookup():
            async with MultiServerClient(research=research) as client:
                with span("lookup", "research__read_approved_research") as info:
                    result = await client.call_tool("research", "read_approved_research",
                                               {"document_id": request["document_id"]})
                    if "error" in result:
                        info["status"] = "unavailable"
                if "error" in result:
                    raise RuntimeError("Document unavailable or digest mismatch")
                print(json.dumps({k: v for k, v in result.items() if k != "text"}))
        asyncio.run(lookup())
        return
    try:
        boto3.client("s3").list_objects_v2(Bucket=request["bucket"], MaxKeys=1)
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "AccessDenied":
            raise
    else:
        raise RuntimeError("Unexpected list permission")
    print("PASS | Bucket listing denied")
    from mcp_clients.multi_server_client import MultiServerClient

    async def smoke():
        async with MultiServerClient(research=research) as servers:
            if set(servers.sessions) != {"finance", "search", "database", "research"}:
                raise RuntimeError("Unexpected MCP server set")
            from agents.mcp_tool_adapter import discover_langchain_tools
            tools = {t.name: t for t in await discover_langchain_tools(servers)}
            tool = tools["research__read_approved_research"]
            from agents.governance import Blocked, dispatch
            from langchain_core.messages import AIMessage
            async def probe(approval):
                message = AIMessage(content="", tool_calls=[dict(
                    id="probe", name=tool.name, args={"document_id": "security_test"})])
                return await dispatch({"messages": [message]}, tools, approval)
            try:
                await probe(None)
            except Blocked as exc:
                if str(exc) != "approval_required":
                    raise
                print("PASS | Missing approval stopped before MCP")
            else:
                raise RuntimeError("Missing approval accepted")
            result = await probe("security_test")
            doc = json.loads(result["messages"][0].content)
            if doc.get("source") != "research://security_test":
                raise RuntimeError("Approved fixture missing or digest mismatch")
            for invalid in ("../drafts/private.md", "unknown"):
                denied = json.loads(await tool.ainvoke({"document_id": invalid}))
                if denied != {"error": "unavailable"}:
                    raise RuntimeError("Unexpected research access")
            print("PASS | Research MCP verified approved fixture and denied two invalid IDs")
    asyncio.run(smoke())
    print("PASS | Four local MCP servers connected")


if __name__ == "__main__":
    sink.set(stdout_event)
    with span("runtime"):
        main()
