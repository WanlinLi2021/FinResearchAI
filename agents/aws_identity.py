"""Startup check for the standard AWS partition. Never assume a role here."""
import os
import re

import boto3


def verify_agent_identity(sts, account: str) -> str:
    if not re.fullmatch(r"[0-9]{12}", account):
        raise RuntimeError("Set FINRESEARCH_ACCOUNT_ID to the trusted AWS account.")
    identity = sts.get_caller_identity()
    prefix = f"arn:aws:sts::{account}:assumed-role/finresearch-agent/"
    arn = identity.get("Arn") or ""
    if identity.get("Account") != account or not re.fullmatch(
        re.escape(prefix) + r"[a-zA-Z0-9_+=,.@-]{2,64}", arn
    ):
        raise RuntimeError("Unexpected AWS identity. Agent startup blocked.")
    return arn


def check_runtime():
    return verify_agent_identity(
        boto3.client("sts"), os.environ.get("FINRESEARCH_ACCOUNT_ID", "")
    )


if __name__ == "__main__":
    check_runtime()
    print("Verified finresearch-agent")
