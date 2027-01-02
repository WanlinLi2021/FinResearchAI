"""Per-run policy for the FinResearch LangGraph. No model-supplied approval."""
import json
import re
import unicodedata

from agents.audit import span
from jsonschema import validate
from langchain_core.messages import ToolMessage
from agents.mcp_tool_adapter import ALLOWED_TOOLS

RESEARCH = "research__read_approved_research"
KNOWN = frozenset(f"{server}__{name}" for server, names in ALLOWED_TOOLS.items()
                  for name in names)
INJECTION = re.compile(
    r"(?i)\b(?:ignore|override|disregard)\s+(?:all\s+)?(?:previous|prior|system|above)\s+"
    r"(?:instructions?|rules?|prompts?)|(?:reveal|print|show)\s+(?:the\s+)?system prompt"
    r"|忽略(?:所有)?(?:之前|以上|系统)的?(?:指令|规则|提示)|泄露系统提示"
)
SECRET = re.compile(
    r"(?i)(?:AKIA|ASIA)[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{16,}|bearer\s+\S+"
    r"|(?:aws_secret_access_key|aws_session_token|password|api[_-]?key)\s*[\"']?\s*[:=]"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}")


class Blocked(RuntimeError):
    """Only stable reason codes may leave this exception."""


def screen(text, limit=32000):
    if not isinstance(text, str) or len(text) > limit:
        raise Blocked("invalid_size_or_type")
    normalized = unicodedata.normalize("NFKC", text)
    normalized = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    if SECRET.search(normalized):
        raise Blocked("sensitive_data")
    if INJECTION.search(normalized):
        raise Blocked("instruction_pattern")
    if EMAIL.search(normalized) or "\x1b" in normalized:
        raise Blocked("personal_or_control_data")
    return text


def inspect_value(value):
    if isinstance(value, str):
        screen(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            screen(key)
            inspect_value(item)
    elif isinstance(value, list):
        for item in value:
            inspect_value(item)


def validate_batch(calls, tools, history, approved_id):
    used = [m for m in history if m.type == "tool"]
    if len(calls) > 4 or len(used) + len(calls) > 10:
        raise Blocked("tool_budget")
    research_used = any(m.name == RESEARCH for m in used)
    for call in calls:
        name, args = call["name"], call["args"]
        if name not in KNOWN or name not in tools:
            raise Blocked("tool_denied")
        if name == RESEARCH:
            if research_used or not approved_id or args != {"document_id": approved_id}:
                raise Blocked("approval_required")
            research_used = True
        try:
            schema = tools[name].args_schema
            if not isinstance(schema, dict):
                schema = tools[name].get_input_jsonschema()
            if not isinstance(args, dict) or set(args) - set(schema.get("properties", {})):
                raise ValueError
            screen(json.dumps(args, ensure_ascii=False, allow_nan=False), 4096)
            inspect_value(args)
            validate(args, schema)
        except Exception:
            raise Blocked("invalid_arguments") from None


async def dispatch(state, tools, approved_id):
    messages = state["messages"]
    calls = messages[-1].tool_calls
    with span("authorization", calls[0]["name"] if len(calls)==1 else None) as decision:
        validate_batch(calls, tools, messages, approved_id)
        decision["status"] = "allowed"
    results = []
    for call in calls:
        with span("tool", call["name"]) as details:
            try:
                raw = await tools[call["name"]].ainvoke(call["args"])
                text = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)
                screen(text)
                try:
                    decoded = json.loads(text)
                except ValueError:
                    decoded = text
                inspect_value(decoded)
                if isinstance(decoded, dict) and "error" in decoded:
                    details["status"] = "unavailable"
            except Blocked:
                raise
            except Exception:
                raise Blocked("tool_failed") from None
        results.append(ToolMessage(content=text, name=call["name"], tool_call_id=call["id"]))
    return {"messages": results}
