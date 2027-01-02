"""Static review contracts for the checked-in templates. No AWS API calls."""
import io
import json
from pathlib import Path
import tarfile

from isolated.launch import context

ROOT = Path(__file__).resolve().parents[1]
IAM = ROOT / "infrastructure/iam"
PREFIX = "arn:aws:s3:::<BUCKET_NAME>/finresearch/research/approved/*"


def statements():
    return json.loads((IAM / "agent-permissions-policy.json").read_text())["Statement"]


def test_trust():
    rules = json.loads((IAM / "agent-trust-policy.json").read_text())["Statement"]
    assert len(rules) == 1
    assert rules[0]["Principal"] == {"AWS": "arn:aws:iam::<ACCOUNT_ID>:user/ostrich"}
    assert rules[0]["Action"] == "sts:AssumeRole" and rules[0]["Effect"] == "Allow"


def test_only_approved_reads():
    allows = [r for r in statements() if r["Effect"] == "Allow"]
    assert len(allows) == 1
    assert allows[0]["Action"] == "s3:GetObject"
    assert allows[0]["Resource"] == PREFIX


def test_outside_reads_denied():
    assert any(r.get("NotResource") == PREFIX and r["Effect"] == "Deny"
               and "Condition" not in r and {"s3:GetObject","s3:GetObjectVersion"} <= set(r["Action"])
               for r in statements())


def test_sensitive_operations_denied():
    denied = set()
    for r in statements():
        if r["Effect"] == "Deny" and r.get("Resource") == "*" and "Condition" not in r:
            denied.update(r["Action"])
    assert {"s3:PutObject*", "s3:DeleteObject*", "s3:RestoreObject", "s3:AbortMultipartUpload",
            "s3:ListBucket*", "s3:ListAllMyBuckets", "iam:*", "sts:AssumeRole",
            "glue:*", "athena:*"} <= denied


def test_build_inputs():
    expected = set("""agents/providers.py agents/audit.py agents/governance.py agents/aws_identity.py
    agents/research_store.py agents/run_agent.py agents/financial_agent.py
    agents/mcp_tool_adapter.py mcp_clients/multi_server_client.py
    mcp_servers/research_server.py mcp_servers/finance_server.py
    mcp_servers/database_server.py mcp_servers/search_server.py
    scripts/init_database.py isolated/runtime.py isolated/Dockerfile""".split())
    with tarfile.open(fileobj=io.BytesIO(context()), mode="r:gz") as archive:
        assert all(item.isfile() for item in archive)
        assert sorted(archive.getnames()) == sorted(expected)


def test_runtime_imports():
    from agents.run_agent import main
    from isolated.runtime import main as runtime
    assert callable(main) and callable(runtime)
