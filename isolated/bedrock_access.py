"""Trusted host only. No role changes unless --apply is explicitly passed."""
import argparse
import json
import os
from pathlib import Path
import re

import boto3
from botocore.exceptions import ClientError

from agents.providers import REGION, MODEL, guardrail_config

ROLE = "finresearch-agent"
NAME = "FinResearchNovaMicroV1"


def policy(account, guard=None):
    if not re.fullmatch("[0-9]{12}", account):
        raise ValueError("Set FINRESEARCH_ACCOUNT_ID")
    path = Path(__file__).resolve().parents[1]/"infrastructure/iam/agent-bedrock-policy.json"
    doc = json.loads(path.read_text().replace("<ACCOUNT_ID>", account))
    expected = [f"arn:aws:bedrock:{REGION}::foundation-model/{MODEL}",
                f"arn:aws:bedrock:{REGION}:{account}:project/default"]
    if doc != {"Version":"2012-10-17", "Statement":[{
        "Sid":"AllowNovaMicroConverse", "Effect":"Allow",
        "Action":"bedrock:InvokeModel", "Resource":expected}]}:
        raise ValueError("Unexpected IAM template. Review before deployment.")
    if guard:
        doc["Statement"].append({
            "Sid":"ApplyApprovedGuardrail", "Effect":"Allow", "Action":"bedrock:ApplyGuardrail",
            "Resource":f"arn:aws:bedrock:{REGION}:{account}:guardrail/{guard['guardrailIdentifier']}"})
    return doc


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    account = os.environ["FINRESEARCH_ACCOUNT_ID"]
    guard = guardrail_config(os.getenv("BEDROCK_GUARDRAIL_ID"), os.getenv("BEDROCK_GUARDRAIL_VERSION"))
    doc = policy(account, guard)
    host = boto3.Session(profile_name="ostrich", region_name=REGION)
    if host.client("sts").get_caller_identity()["Arn"] != f"arn:aws:iam::{account}:user/ostrich":
        raise SystemExit("Unexpected host identity")
    info = host.client("bedrock").get_foundation_model(modelIdentifier=MODEL)["modelDetails"]
    if (info["modelId"] != MODEL or info["modelLifecycle"]["status"] != "ACTIVE"
            or "ON_DEMAND" not in info["inferenceTypesSupported"]):
        raise SystemExit("Review model availability. No IAM change.")
    print("ACTIVE |", REGION, MODEL)
    iam = host.client("iam")
    if iam.get_role(RoleName=ROLE)["Role"]["Arn"] != f"arn:aws:iam::{account}:role/{ROLE}":
        raise SystemExit("Unexpected role")
    print(json.dumps(doc, indent=2))
    params = dict(RoleName=ROLE, PolicyName=NAME)
    try:
        old = iam.get_role_policy(**params)["PolicyDocument"]
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NoSuchEntity":
            raise
    else:
        if old != doc:
            raise SystemExit("Different policy already exists. Refusing replacement.")
        print("Policy already matches")
        return
    if not args.apply:
        print("Preview only. No IAM change or inference.")
        return
    iam.put_role_policy(**params, PolicyDocument=json.dumps(doc))
    if iam.get_role_policy(**params)["PolicyDocument"] != doc:
        raise SystemExit("Readback differs. Check IAM before continuing.")
    print("Verified inline policy:", NAME)


if __name__ == "__main__":
    main()
