"""Run from repo root with python -m isolated.launch build|check|demo."""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import uuid

import boto3

from agents.aws_identity import verify_agent_identity

IMAGE = "finresearch-agent:local"
FILES = """agents/aws_identity.py agents/research_store.py agents/run_agent.py
agents/financial_agent.py agents/mcp_tool_adapter.py mcp_clients/multi_server_client.py
mcp_servers/finance_server.py mcp_servers/database_server.py mcp_servers/search_server.py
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
    if mode == "check":
        request["key"] = os.environ["APPROVED_KEY"]
    elif mode == "demo":
        request["api_key"] = os.environ["OPENAI_API_KEY"]
    else:
        raise ValueError("Unknown mode")
    sts = boto3.Session(profile_name="ostrich", region_name=region).client("sts")
    if sts.get_caller_identity()["Arn"] != f"arn:aws:iam::{account}:user/ostrich":
        raise RuntimeError("Unexpected launcher identity")
    result = sts.assume_role(RoleArn=role, DurationSeconds=900,
                             RoleSessionName="fr-docker-" + uuid.uuid4().hex)
    c = result["Credentials"]
    request["credentials"] = dict(aws_access_key_id=c["AccessKeyId"],
                                  aws_secret_access_key=c["SecretAccessKey"],
                                  aws_session_token=c["SessionToken"])
    session = boto3.Session(region_name=region, **request["credentials"])
    verify_agent_identity(session.client("sts"), account)
    return json.dumps(request).encode()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["build", "check", "demo"])
    mode = parser.parse_args().mode
    if mode == "build":
        subprocess.run(["docker", "build", "-f", "isolated/Dockerfile", "-t", IMAGE, "-"],
                       input=context(), check=True)
        return
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True
    ).strip()
    subprocess.run(["docker", "run", "--rm", "-i", "--pull=never", "--read-only",
                    "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
                    "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=10001:10001",
                    "--pids-limit=128", "--memory=1g", "--cpus=1", image],
                   input=payload(mode), check=True)


if __name__ == "__main__":
    main()
