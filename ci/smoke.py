"""Exercise the real container entry point with synthetic AWS boundaries."""
import io
import json
import runpy
from contextlib import redirect_stdout
from unittest.mock import patch

from botocore.exceptions import ClientError
from mcp_servers.research_server import PREFIX, FIXTURE

request = dict(account="123456789012", region="us-east-1", credentials={},
               bucket="sample", key=PREFIX+"security-tests/ci.md", mode="check")
out = io.StringIO()
with (patch("sys.stdin", io.StringIO(json.dumps(request))),
      patch("agents.research_store.make_reader", return_value=lambda key: FIXTURE),
      patch("boto3.client") as aws, redirect_stdout(out)):
    aws.return_value.list_objects_v2.side_effect = ClientError(
        {"Error": {"Code": "AccessDenied"}}, "ListObjectsV2")
    runpy.run_module("isolated.runtime", run_name="__main__")
for marker in ("Missing approval stopped before MCP", "Four local MCP servers connected",
               "Research MCP verified approved fixture"):
    if marker not in out.getvalue():
        raise SystemExit("Incomplete MCP smoke test")
print("PASS | Container + MCP + governance (AWS mocked)")
