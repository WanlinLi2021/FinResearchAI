"""Small text/tool adapter for the two methods used by financial_agent."""
import asyncio
import os
import re
from dataclasses import dataclass, replace

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.utils.function_calling import convert_to_openai_tool

from agents.aws_identity import verify_agent_identity
from agents.governance import Blocked, screen

MODEL = "amazon.nova-micro-v1:0"
REGION = "us-east-1"


def guardrail_config(identifier, version):
    if identifier is None and version is None:
        return None
    if not (re.fullmatch("[a-z0-9]+", identifier or "") and
            re.fullmatch("[1-9][0-9]{0,7}", version or "")):
        raise ValueError("Set both guardrail ID and published numeric version")
    return {"guardrailIdentifier": identifier, "guardrailVersion": version}


def messages_for(history):
    system, messages = [], []
    for item in history:
        if item.type == "system":
            if messages:
                raise Blocked("invalid_model_call")
            system.append({"text": item.content})
            continue
        if item.type == "tool":
            result = {"toolResult": {"toolUseId": item.tool_call_id,
                                     "content": [{"text": item.content}]}}
            if messages and messages[-1]["role"] == "user" and "toolResult" in messages[-1]["content"][0]:
                messages[-1]["content"].append(result)
            else:
                messages.append({"role": "user", "content": [result]})
            continue
        if item.type not in {"human", "ai"} or not isinstance(item.content, str):
            raise Blocked("invalid_model_call")
        content = [{"text": item.content}] if item.content.strip() else []
        if item.type == "ai":
            content.extend({"toolUse": {"toolUseId": c["id"], "name": c["name"],
                                        "input": c["args"]}} for c in item.tool_calls)
        if not content:
            raise Blocked("invalid_model_call")
        messages.append({"role": "assistant" if item.type == "ai" else "user", "content": content})
    return {"messages": messages, **({"system": system} if system else {})}


def parse_response(response):
    stop = response["stopReason"]
    if stop in {"guardrail_intervened", "content_filtered"}:
        raise Blocked("bedrock_filter")
    if stop not in {"end_turn", "tool_use"}:
        raise Blocked("incomplete_response")
    texts, calls = [], []
    for block in response["output"]["message"]["content"]:
        if "text" in block:
            texts.append(block["text"])
        elif "toolUse" in block:
            t = block["toolUse"]
            if not isinstance(t["input"], dict) or not t["toolUseId"]:
                raise Blocked("invalid_model_call")
            calls.append(dict(name=t["name"], id=t["toolUseId"], args=t["input"]))
        else:
            raise Blocked("invalid_model_call")
    if (bool(calls) != (stop == "tool_use") or len({c["id"] for c in calls}) != len(calls)
            or not (calls or "".join(texts).strip())):
        raise Blocked("invalid_model_call")
    usage = response.get("usage", {})
    counts = None
    if "inputTokens" in usage and "outputTokens" in usage:
        i, o = usage["inputTokens"], usage["outputTokens"]
        counts = dict(input_tokens=i, output_tokens=o, total_tokens=i+o)
    return AIMessage(content="\n".join(texts), tool_calls=calls, usage_metadata=counts)


@dataclass(frozen=True)
class Nova:
    client: object
    guardrail: dict | None = None
    specs: tuple = ()
    max_tokens: int = 512
    provider = "bedrock"

    def bind_tools(self, tools):
        specs = []
        for tool in tools:
            fn = convert_to_openai_tool(tool)["function"]
            specs.append({"toolSpec": {"name": fn["name"],
                         "description": fn.get("description") or fn["name"],
                         "inputSchema": {"json": fn["parameters"]}}})
        return replace(self, specs=tuple(specs))

    async def ainvoke(self, messages):
        params = dict(modelId=MODEL, **messages_for(messages),
                      inferenceConfig={"temperature": 0.0, "maxTokens": self.max_tokens})
        if self.specs:
            params["toolConfig"] = {"tools": list(self.specs)}
        if self.guardrail:
            params["guardrailConfig"] = self.guardrail
        try:
            response = await asyncio.to_thread(self.client.converse, **params)
        except ClientError as exc:
            reason = {"AccessDeniedException": "bedrock_denied",
                      "ValidationException": "bedrock_validation",
                      "ThrottlingException": "rate_limit"}.get(exc.response["Error"]["Code"], "bedrock_error")
            raise RuntimeError(reason) from None
        except BotoCoreError:
            raise RuntimeError("bedrock_error") from None
        return parse_response(response)


def create_model(provider, *, guardrail=None):
    if provider == "openai":
        if guardrail is not None:
            raise ValueError("Bedrock guardrail cannot be applied to OpenAI")
        from langchain_openai import ChatOpenAI
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY is not configured")
        return ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
                          temperature=0, timeout=30, max_retries=1)
    if provider != "bedrock":
        raise ValueError("Unknown model provider")
    if os.getenv("AWS_BEARER_TOKEN_BEDROCK"):
        raise RuntimeError("Use STS credentials only")
    if guardrail is not None:
        guardrail = guardrail_config(guardrail["guardrailIdentifier"], guardrail["guardrailVersion"])
        if not guardrail:
            raise ValueError("Invalid guardrail")
    # The launcher installs the 15-minute role in the container's default session.
    session = boto3.DEFAULT_SESSION
    if session is None:
        raise RuntimeError("Use the isolated Bedrock launcher")
    cfg = Config(ignore_configured_endpoint_urls=True, connect_timeout=5,
                 read_timeout=45, retries={"total_max_attempts": 1})
    verify_agent_identity(session.client("sts", region_name=REGION, config=cfg),
                          os.environ["FINRESEARCH_ACCOUNT_ID"])
    return Nova(session.client("bedrock-runtime", region_name=REGION, config=cfg), guardrail)


async def probe(guardrail=None):
    from agents.audit import span
    model = replace(create_model("bedrock", guardrail=guardrail), max_tokens=32)
    with span("model") as metrics:
        metrics["provider"] = "bedrock"
        reply = await model.ainvoke([HumanMessage(content="Reply with only the word READY.")])
        for k in ("input_tokens", "output_tokens"):
            metrics[k] = (reply.usage_metadata or {}).get(k)
        if screen(reply.content).strip().upper().rstrip(".") != "READY":
            raise RuntimeError("Unexpected probe response")
    print("PASS | Bedrock Converse |", REGION, MODEL)
