"""Build an approved-document reader bound to a verified credential snapshot."""
import re

import boto3
from botocore.config import Config

from agents.aws_identity import verify_agent_identity

PREFIX = "finresearch/research/approved/"
LIMIT = 1024 * 1024


def make_reader(session, account, bucket):
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket):
        raise ValueError("Expected a bucket name")
    credentials = session.get_credentials()
    if not credentials or not session.region_name:
        raise RuntimeError("Missing credentials or region")
    frozen = credentials.get_frozen_credentials()
    if not all([frozen.access_key, frozen.secret_key, frozen.token]):
        raise RuntimeError("Temporary credentials required")
    scoped = boto3.Session(
        region_name=session.region_name,
        aws_access_key_id=frozen.access_key,
        aws_secret_access_key=frozen.secret_key,
        aws_session_token=frozen.token,
    )
    config = Config(ignore_configured_endpoint_urls=True, connect_timeout=5,
                    read_timeout=15, retries={"total_max_attempts": 2})
    verify_agent_identity(scoped.client("sts", config=config), account)
    s3 = scoped.client("s3", config=config)

    def read(key):
        if not key.startswith(PREFIX) or len(key.encode()) > 1024:
            raise ValueError("Outside approved prefix")
        parts = key[len(PREFIX):].split("/")
        if not key.endswith(".md") or not all(
            re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", p) for p in parts
        ):
            raise ValueError("Invalid document key")
        result = s3.get_object(Bucket=bucket, Key=key, ExpectedBucketOwner=account)
        with result["Body"] as stream:
            data = stream.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("Document exceeds 1 MiB")
        return data.decode("utf-8")

    return read
