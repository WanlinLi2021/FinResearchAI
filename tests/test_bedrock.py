import asyncio
import json
from pathlib import Path
from unittest.mock import Mock, patch

import boto3
import pytest
from botocore.stub import Stubber
from botocore.exceptions import ClientError
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage

from agents.audit import sink
from agents.providers import MODEL, REGION, Nova, create_model, guardrail_config, messages_for, parse_response
from agents.financial_agent import build_financial_agent
from agents.governance import Blocked, RESEARCH
from agents.mcp_tool_adapter import discover_langchain_tools
from mcp_servers.research_server import build_server, FIXTURE, PREFIX
from mcp_clients.multi_server_client import MultiServerClient
from isolated import launch

ACCOUNT = "123456789012"


def response(block, stop="end_turn"):
    return dict(output={"message": {"role": "assistant", "content": [block]}},
                stopReason=stop, usage={"inputTokens": 9, "outputTokens": 4, "totalTokens": 13},
                metrics={"latencyMs": 5})


def test_converse_stubber():
    client = boto3.client("bedrock-runtime", region_name=REGION,
                          aws_access_key_id="test", aws_secret_access_key="test")
    cfg = guardrail_config("example", "1")
    with Stubber(client) as stub:
        stub.add_response("converse", response({"text": "READY"}), {
            "modelId": "amazon.nova-micro-v1:0", "guardrailConfig": cfg,
            "messages": [{"role": "user", "content": [{"text": "ok"}]}],
            "inferenceConfig": {"maxTokens": 512, "temperature": 0.0}})
        msg = asyncio.run(Nova(client, cfg).ainvoke([HumanMessage(content="ok")]))
        assert msg.content == "READY" and msg.usage_metadata["total_tokens"] == 13
        stub.assert_no_pending_responses()


@pytest.mark.parametrize("approved", [True, False])
def test_graph_mcp(approved):
    client = Mock()
    client.converse.side_effect = [
        response({"toolUse": {"toolUseId": "t1", "name": RESEARCH,
                               "input": {"document_id": "security_test"}}}, "tool_use"),
        response({"text": "Synthetic. Source research://security_test"})]
    read = Mock(return_value=FIXTURE)
    records = []

    async def run():
        server = build_server(read, PREFIX + "security-tests/test.md")
        async with MultiServerClient(research=server) as mcp:
            tools = await discover_langchain_tools(mcp)
            graph = build_financial_agent(Nova(client), tools,
                                          approved_id="security_test" if approved else None)
            try:
                result = await graph.ainvoke({"messages": [HumanMessage(content="Summarize")]})
            except Blocked as exc:
                assert not approved and str(exc) == "approval_required"
                read.assert_not_called()
                return
            assert approved and "research://" in result["messages"][-1].content
            read.assert_called_once()
            params = client.converse.call_args.kwargs
            assert len(params["toolConfig"]["tools"]) == 7
            assert params["messages"][-1]["content"][0]["toolResult"]["toolUseId"] == "t1"
            assert params["system"] and params["messages"][-2]["role"] == "assistant"

    token = sink.set(records.append)
    try:
        asyncio.run(run())
    finally:
        sink.reset(token)
    models = [r for r in records if r["event"] == "model"]
    assert len(models) == (2 if approved else 1)
    assert all(r["provider"] == "bedrock" and r["input_tokens"] == 9 for r in models)
    assert "Synthetic" not in str(records)


def test_parallel_results():
    history = [AIMessage(content="", tool_calls=[dict(id=x, name="test", args={}) for x in "ab"])]
    history.extend(ToolMessage(content="ok", tool_call_id=x) for x in "ab")
    assert len(messages_for(history)["messages"][-1]["content"]) == 2


@pytest.mark.parametrize("reason", ["guardrail_intervened", "content_filtered", "max_tokens", "tool_use"])
def test_reject(reason):
    with pytest.raises(Blocked):
        parse_response(response({"text":"unsafe"}, reason))


@pytest.mark.parametrize("args", [("abc",None), (None,"1"), ("abc","DRAFT")])
def test_incomplete_guardrail(args):
    with pytest.raises(ValueError):
        guardrail_config(*args)


def test_denied():
    client = Mock()
    client.converse.side_effect = ClientError({"Error":{"Code":"AccessDeniedException",
                                                        "Message":"private"}}, "Converse")
    with pytest.raises(RuntimeError, match="^bedrock_denied$"):
        asyncio.run(Nova(client).ainvoke([HumanMessage(content="probe")]))
    client.converse.assert_called_once()


def test_reject_provider():
    with pytest.raises(ValueError):
        create_model("automatic")


def test_role_guard(monkeypatch):
    monkeypatch.setenv("FINRESEARCH_ACCOUNT_ID", ACCOUNT)
    with patch("boto3.DEFAULT_SESSION") as session:
        session.client.return_value.get_caller_identity.return_value = dict(
            Account=ACCOUNT, Arn=f"arn:aws:iam::{ACCOUNT}:user/ostrich")
        with pytest.raises(RuntimeError):
            create_model("bedrock")
        assert session.client.call_count == 1


def test_payload_separation():
    env = dict(FINRESEARCH_ACCOUNT_ID=ACCOUNT, AWS_REGION=REGION, BUCKET_NAME="example",
               FINRESEARCH_PROVIDER="bedrock", OPENAI_API_KEY="never-send")
    sts = Mock()
    sts.get_caller_identity.side_effect = [
        {"Arn":f"arn:aws:iam::{ACCOUNT}:user/ostrich"},
        {"Account": ACCOUNT, "Arn":f"arn:aws:sts::{ACCOUNT}:assumed-role/finresearch-agent/local"}]
    sts.assume_role.return_value = {"Credentials":dict(AccessKeyId="a",SecretAccessKey="b",SessionToken="c")}
    with patch.dict("os.environ",env,clear=True), patch("boto3.Session") as session:
        session.return_value.client.return_value = sts
        payload = json.loads(launch.payload("demo"))
        assert payload["provider"]=="bedrock" and "api_key" not in payload


def test_model_policy():
    policy = Path(__file__).resolve().parents[1]/"infrastructure/iam/agent-bedrock-policy.json"
    rule, = json.loads(policy.read_text())["Statement"]
    assert rule["Action"]=="bedrock:InvokeModel" and rule["Effect"]=="Allow"
    assert set(rule["Resource"]) == {
        f"arn:aws:bedrock:us-east-1::foundation-model/{MODEL}",
        "arn:aws:bedrock:us-east-1:<ACCOUNT_ID>:project/default"}


def test_openai(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "mock")
    with patch("langchain_openai.ChatOpenAI") as factory:
        assert create_model("openai") is factory.return_value


@pytest.mark.parametrize("apply,existing", [(False, False), (True, False), (True, True)])
def test_host_access(apply, existing, monkeypatch):
    from isolated import bedrock_access as access
    monkeypatch.setattr("sys.argv", ["preview"] + (["--apply"] if apply else []))
    host = Mock()
    host.get_caller_identity.return_value = {"Arn":f"arn:aws:iam::{ACCOUNT}:user/ostrich"}
    host.get_foundation_model.return_value = {"modelDetails": {
        "modelId": MODEL, "modelLifecycle":{"status":"ACTIVE"}, "inferenceTypesSupported":["ON_DEMAND"]}}
    host.get_role.return_value = {"Role":{"Arn":f"arn:aws:iam::{ACCOUNT}:role/finresearch-agent"}}
    host.get_role_policy.side_effect = [
        {"PolicyDocument":{}} if existing else ClientError({"Error":{"Code":"NoSuchEntity"}}, "GetRolePolicy"),
        {"PolicyDocument":access.policy(ACCOUNT)}]
    with patch.dict("os.environ", {"FINRESEARCH_ACCOUNT_ID":ACCOUNT}, clear=True), patch("boto3.Session") as session:
        session.return_value.client.return_value = host
        if existing:
            with pytest.raises(SystemExit, match="Refusing"):
                access.main()
        else:
            access.main()
    assert host.put_role_policy.call_count == int(apply and not existing)
    host.converse.assert_not_called()


def test_optional_guardrail_scope():
    from isolated.bedrock_access import policy
    rule = policy(ACCOUNT, guardrail_config("guard1","2"))["Statement"][1]
    assert rule["Action"] == "bedrock:ApplyGuardrail"
    assert rule["Resource"] == f"arn:aws:bedrock:us-east-1:{ACCOUNT}:guardrail/guard1"
