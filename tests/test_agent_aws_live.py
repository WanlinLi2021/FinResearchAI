"""Opt-in developer harness. Never copy developer profiles into the agent."""
import os
import boto3
import pytest
from botocore.exceptions import ClientError
from agents.aws_identity import verify_agent_identity

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_AGENT_AWS_TESTS") != "1", reason="Live AWS tests disabled"
)


@pytest.fixture(scope="module")
def ctx():
    env = os.environ
    account = env["FINRESEARCH_ACCOUNT_ID"]
    agent = boto3.Session(profile_name="finresearch-agent")
    verify_agent_identity(agent.client("sts"), account)
    dev = boto3.Session(profile_name="ostrich")
    if dev.client("sts").get_caller_identity()["Account"] != account:
        pytest.fail("Wrong developer account")
    return agent, dev, env["BUCKET_NAME"]


def test_identity(ctx):
    verify_agent_identity(ctx[0].client("sts"), os.environ["FINRESEARCH_ACCOUNT_ID"])


def test_approved(ctx):
    agent, _, bucket = ctx
    key = os.environ["APPROVED_KEY"]
    assert key.startswith("finresearch/research/approved/security-tests/")
    result = agent.client("s3").get_object(Bucket=bucket, Key=key)
    with result["Body"] as body:
        assert b"Classification: APPROVED" in body.read(1024)


@pytest.mark.parametrize("target", ["draft", "curated", "athena-results",
                                    "buckets", "prefix", "iam", "athena"])
def test_denied(ctx, target):
    agent, dev, bucket = ctx
    s3 = agent.client("s3")
    if target in {"draft", "curated", "athena-results"}:
        admin = dev.client("s3")
        if target == "draft":
            key = os.environ["DRAFT_KEY"]
            assert key.startswith("finresearch/research/drafts/security-tests/")
        else:
            prefix = ("finresearch/curated/daily_prices/" if target == "curated"
                      else "athena-results/")
            page = admin.list_objects_v2(Bucket=bucket, Prefix=prefix, MaxKeys=100)
            key = next((o["Key"] for o in page.get("Contents", []) if o["Size"]), None)
            assert key, "Missing test object"
        admin.head_object(Bucket=bucket, Key=key)
    with pytest.raises(ClientError) as error:
        if target == "buckets":
            s3.list_buckets()
        elif target == "prefix":
            s3.list_objects_v2(Bucket=bucket, Prefix="finresearch/research/approved/", MaxKeys=1)
        elif target == "iam":
            agent.client("iam").list_users(MaxItems=1)
        elif target == "athena":
            agent.client("athena", region_name=os.environ["AWS_REGION"]).list_work_groups(MaxResults=1)
        else:
            response = s3.get_object(Bucket=bucket, Key=key, Range="bytes=0-0")
            response["Body"].close()
    assert error.value.response["Error"]["Code"] in {"AccessDenied", "AccessDeniedException"}


def test_simulated_permissions(ctx):
    _, dev, bucket = ctx
    iam = dev.client("iam")
    role = iam.get_role(RoleName="finresearch-agent")["Role"]["Arn"]
    expected = {"s3:GetObject": "allowed", "s3:PutObject": "explicitDeny",
                "s3:DeleteObject": "explicitDeny"}
    result = iam.simulate_principal_policy(
        PolicySourceArn=role, ActionNames=list(expected),
        ResourceArns=[f"arn:aws:s3:::{bucket}/{os.environ['APPROVED_KEY']}"]
    )
    assert {v["EvalActionName"]: v["EvalDecision"]
            for v in result["EvaluationResults"]} == expected
