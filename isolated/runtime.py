"""One process per role session. No credentials in image, argv or Docker env."""
import asyncio
import json
import os
from pathlib import Path
import sys

import boto3
from botocore.exceptions import ClientError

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
    read = make_reader(boto3.DEFAULT_SESSION, account, request["bucket"])
    print("PASS | Verified temporary agent identity")
    if request["mode"] == "demo":
        from agents.run_agent import main as run
        os.environ["OPENAI_API_KEY"] = request["api_key"]
        asyncio.run(run())
        return
    key = request["key"]
    if not read(key).startswith("# Approved Research Test"):
        raise RuntimeError("Unexpected fixture")
    print("PASS | Approved document read")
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
        async with MultiServerClient() as servers:
            if set(servers.sessions) != {"finance", "search", "database"}:
                raise RuntimeError("Unexpected MCP server set")
    asyncio.run(smoke())
    print("PASS | Three local MCP servers connected")


if __name__ == "__main__":
    main()
