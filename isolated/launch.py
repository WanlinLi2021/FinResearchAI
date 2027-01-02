"""Run from repo root with python -m isolated.launch build|check|demo."""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import uuid

import boto3

from agents.audit import emit, trace_id
from isolated.audit_log import trace, relay
from agents.aws_identity import verify_agent_identity

IMAGE = "finresearch-agent:local"
FILES = """agents/providers.py agents/audit.py agents/governance.py agents/aws_identity.py agents/research_store.py agents/run_agent.py
agents/financial_agent.py agents/mcp_tool_adapter.py mcp_clients/multi_server_client.py
mcp_servers/research_server.py mcp_servers/finance_server.py mcp_servers/database_server.py mcp_servers/search_server.py
scripts/init_database.py isolated/runtime.py isolated/Dockerfile""".split()


def context():
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as tar:
        for name in FILES:
            path = Path(name)
            if path.resolve() != Path.cwd() / path or not path.is_file():
                raise ValueError(f"Missing or linked build input: {name}")
            tar.add(path, arcname=name, recursive=False)
    return output.getvalue()


def payload(mode):
    account = os.environ["FINRESEARCH_ACCOUNT_ID"]
    region = os.environ["AWS_REGION"]
    role = f"arn:aws:iam::{account}:role/finresearch-agent"
    request = dict(mode=mode, region=region, account=account, bucket=os.environ["BUCKET_NAME"])
    provider = "bedrock" if mode == "bedrock-probe" else os.getenv("FINRESEARCH_PROVIDER", "openai")
    if mode in {"demo", "review", "bedrock-probe"}:
        if provider not in {"openai", "bedrock"}:
            raise ValueError("Invalid FINRESEARCH_PROVIDER")
        request["provider"] = provider
        if provider == "bedrock":
            from agents.providers import guardrail_config
            request["guardrail"] = guardrail_config(os.getenv("BEDROCK_GUARDRAIL_ID"),
                                                    os.getenv("BEDROCK_GUARDRAIL_VERSION"))
        elif "BEDROCK_GUARDRAIL_ID" in os.environ or "BEDROCK_GUARDRAIL_VERSION" in os.environ:
            raise ValueError("Unset Bedrock guardrail settings before choosing OpenAI")
    if mode in {"research", "review", "check"}:
        request["key"] = os.environ["APPROVED_KEY"]
    if mode == "review":
        if not sys.stdin.isatty():
            emit("approval", "denied")
            raise SystemExit("Interactive review required")
        print("One synthetic security_test read. Evidence goes to",
              "Amazon Bedrock (us-east-1)" if provider == "bedrock" else "OpenAI",
              "and API charges apply.")
        if input("Type APPROVE security_test to continue: ") != "APPROVE security_test":
            emit("approval", "denied")
            raise SystemExit("Denied before STS and model invocation")
        emit("approval", "allowed", tool="research__read_approved_research")
    elif mode == "research":
        if os.getenv("RESEARCH_CATALOG"):
            request["catalog"] = json.loads(Path(os.environ["RESEARCH_CATALOG"]).read_text())
        request["document_id"] = os.getenv("DOCUMENT_ID", "security_test")
    elif mode not in {"check", "demo", "bedrock-probe"}:
        raise ValueError("Unknown mode")
    if mode in {"demo", "review"} and provider == "openai":
        request["api_key"] = os.environ["OPENAI_API_KEY"]
    sts = boto3.Session(profile_name="ostrich", region_name=region).client("sts")
    if sts.get_caller_identity()["Arn"] != f"arn:aws:iam::{account}:user/ostrich":
        raise RuntimeError("Unexpected launcher identity")
    result = sts.assume_role(RoleArn=role, DurationSeconds=900,
                             RoleSessionName="fr-docker-" + (trace_id.get() or uuid.uuid4().hex))
    c = result["Credentials"]
    request["credentials"] = dict(aws_access_key_id=c["AccessKeyId"],
                                  aws_secret_access_key=c["SecretAccessKey"],
                                  aws_session_token=c["SessionToken"])
    session = boto3.Session(region_name=region, **request["credentials"])
    verify_agent_identity(session.client("sts"), account)
    return json.dumps(request).encode()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["build", "check", "demo", "research", "review", "bedrock-probe"])
    mode = parser.parse_args().mode
    if mode == "build":
        subprocess.run(["docker", "build", "-f", "isolated/Dockerfile", "-t", IMAGE, "-"],
                       input=context(), check=True)
        return
    with trace(mode):
        execute(mode)


def execute(mode):
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True
    ).strip()
    try:
        data = payload(mode)
    except SystemExit:
        raise
    except Exception:
        emit("identity", "error", reason="failure")
        raise
    emit("identity", "ok")
    result = subprocess.run(["docker", "run", "--rm", "-i", "--pull=never", "--read-only",
                    "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
                    "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=10001:10001",
                    "--pids-limit=128", "--memory=1g", "--cpus=1", image],
                   input=data, stdout=subprocess.PIPE, check=False)
    complete = relay(result.stdout.decode("utf-8", errors="replace"))
    result.check_returncode()
    if not complete:
        raise RuntimeError("Missing Step 12 runtime event. Rebuild the image.")


if __name__ == "__main__":
    main()
