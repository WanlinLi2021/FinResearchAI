"""Small closed-schema events. No free text, arguments or provider payloads."""
from contextvars import ContextVar
from contextlib import contextmanager
import json
import time
from datetime import datetime, timezone

PREFIX = "FR_AUDIT_V1 "
trace_id = ContextVar("trace_id", default=None)
sink = ContextVar("audit_sink", default=None)
EVENTS = set("run approval identity input preflight model authorization tool output runtime lookup".split())
STATES = set("started allowed denied ok error blocked unavailable".split())
REASONS = set(("approval_required invalid_arguments tool_budget invalid_size_or_type "
               "sensitive_data instruction_pattern personal_or_control_data tool_denied "
               "tool_failed invalid_model_call untrusted_tool_set rate_limit recursion "
               "bedrock_denied bedrock_error bedrock_filter incomplete_response bedrock_validation timeout cancelled failure").split())
TOOLS = set(("research__read_approved_research athena__get_market_prices "
             "finance__calculate_gross_margin finance__calculate_current_ratio "
             "finance__calculate_roe database__list_companies "
             "database__get_financial_statement search__search_financial_news").split())


def clean(event, status, *, reason=None, tool=None, elapsed_ms=None,
          input_tokens=None, output_tokens=None, provider=None):
    if event not in EVENTS or status not in STATES:
        raise ValueError("Invalid event")
    row = dict(event=event, status=status)
    if provider in ("openai", "bedrock"):
        row["provider"] = provider
    if reason is not None:
        row["reason"] = reason if reason in REASONS else "failure"
    if tool in TOOLS:
        row["tool"] = tool
    for k, v in (("elapsed_ms", elapsed_ms), ("input_tokens", input_tokens),
                 ("output_tokens", output_tokens)):
        if type(v) is int and 0 <= v < 10**12:
            row[k] = v
    return row


def emit(*args, **kwargs):
    write = sink.get()
    if write:
        write(clean(*args, **kwargs))


def stdout_event(row):
    row["timestamp"] = datetime.now(timezone.utc).isoformat()
    print(PREFIX + json.dumps(row), flush=True)


@contextmanager
def span(event, tool=None):
    start = time.monotonic()
    details = {"tool": tool}
    try:
        yield details
    except BaseException as exc:
        code = str(exc) if type(exc).__name__ == "Blocked" else None
        if type(exc) is RuntimeError and str(exc) in REASONS:
            details["reason"] = str(exc)
        reason = details.get("reason") or code or {"TimeoutError": "timeout", "RateLimitError": "rate_limit",
                          "CancelledError": "cancelled"}.get(type(exc).__name__, "failure")
        details.update(status="blocked" if code else "error", reason=reason)
        raise
    finally:
        details["elapsed_ms"] = int((time.monotonic()-start)*1000)
        emit(event, details.pop("status", "ok"), **details)
