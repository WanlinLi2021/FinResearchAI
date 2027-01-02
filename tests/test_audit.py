import json
import asyncio
from decimal import Decimal
from unittest.mock import Mock, patch
import pytest
from langchain_core.messages import HumanMessage, AIMessage
from agents.audit import emit, span, PREFIX
from agents.financial_agent import build_financial_agent
from agents.governance import Blocked
from isolated.audit_log import trace, relay, summary
from isolated import launch


def records(root):
    path, = root.glob("*.jsonl")
    assert path.stat().st_mode & 0o777 == 0o600
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_graph(tmp_path):
    model = Mock()
    async def reply(messages):
        return AIMessage(content="private output", usage_metadata={
            "input_tokens":10, "output_tokens":5, "total_tokens":15})
    model.bind_tools.return_value.ainvoke = reply
    with trace("demo",tmp_path) as tid:
        graph = build_financial_agent(model, [])
        asyncio.run(graph.ainvoke({"messages":[HumanMessage(content="private prompt")]}))
    rows = records(tmp_path)
    assert {r["trace_id"] for r in rows} == {tid}
    assert "private" not in str(rows)
    assert summary(rows,[Decimal(1),Decimal(2)])["estimated_usd"] == "0.00002"


def test_redact(tmp_path):
    with pytest.raises(Blocked):
        with trace("check",tmp_path):
            emit("tool","error",tool="hidden",reason="hidden",input_tokens="hidden")
            with span("authorization"):
                raise Blocked("approval_required")
    rows = records(tmp_path)
    assert "hidden" not in str(rows)
    assert rows[-2]["reason"] == "approval_required"
    assert rows[-1]["status"] == "error"


def test_missing(tmp_path):
    with trace("demo",tmp_path):
        emit("model","ok")
    result = summary(records(tmp_path),[Decimal(1),Decimal(1)])
    assert result["input_tokens"] is None and result["estimated_usd"] is None


def test_untrusted_fields(tmp_path):
    with trace("check",tmp_path):
        with pytest.raises(TypeError):
            relay(PREFIX+'{"event":"tool","status":"ok","secret":"hidden"}')
        with pytest.raises(ValueError):
            relay(PREFIX+'{"event":"approval","status":"allowed"}')
    assert "hidden" not in str(records(tmp_path))


def test_approval(tmp_path,monkeypatch):
    for k in ("FINRESEARCH_ACCOUNT_ID","AWS_REGION","APPROVED_KEY","BUCKET_NAME"):
        monkeypatch.setenv(k,"hidden")
    with pytest.raises(SystemExit), trace("review",tmp_path), patch("sys.stdin.isatty",return_value=True), patch("builtins.input",return_value="hidden"):
        launch.payload("review")
    rows = records(tmp_path)
    assert rows[1]["status"] == "denied" and "hidden" not in str(rows)


def test_relay(tmp_path):
    with trace("check",tmp_path):
        assert relay('hidden\n'+PREFIX+'{"event":"runtime","status":"ok"}')
    assert "hidden" not in str(records(tmp_path))
