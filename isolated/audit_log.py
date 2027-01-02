"""One private JSONL per CLI invocation. Run python -m isolated.audit_log."""
import argparse
import json
import os
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from agents.audit import PREFIX, clean, emit, sink, trace_id

ROOT = Path.home() / ".finresearch" / "audit"


@contextmanager
def trace(mode, root=None):
    root = root or ROOT
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    tid = uuid.uuid4().hex
    path = root / (tid + ".jsonl")
    start = time.monotonic()
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        def write(row):
            record = dict(trace_id=tid, mode=mode, timestamp=row.pop("timestamp", datetime.now(timezone.utc).isoformat()),
                          **row)
            f.write(json.dumps(record)+"\n")
            f.flush()
        identifier = trace_id.set(tid)
        token = sink.set(write)
        print("Audit:", path)
        status = "error"
        try:
            emit("run", "started")
            yield tid
            status = "ok"
        finally:
            try:
                emit("run", status, elapsed_ms=int((time.monotonic()-start)*1000))
            finally:
                sink.reset(token)
                trace_id.reset(identifier)


def relay(output):
    completed = False
    for line in output.splitlines():
        if not line.startswith(PREFIX):
            print(line)
            continue
        data = json.loads(line[len(PREFIX):])
        timestamp = data.pop("timestamp", None)
        row = clean(**data)
        if row["event"] in {"approval", "run"}:
            raise ValueError("Host-only event")
        if timestamp:
            row["timestamp"] = datetime.fromisoformat(timestamp).isoformat()
        sink.get()(row)
        if row["event"] == "runtime" and row["status"] == "ok":
            completed = True
    return completed


def summary(rows, rates=None):
    models = [r for r in rows if r["event"] == "model"]
    known = all("input_tokens" in r and "output_tokens" in r for r in models)
    totals = [sum(m[k] for m in models) if known else None
              for k in ("input_tokens", "output_tokens")]
    estimate = None
    if known and rates and models:
        estimate = str(sum(n*p for n,p in zip(totals, rates)) / Decimal(1000000))
    last = rows[-1]
    denied = any(r["event"] == "approval" and r["status"] == "denied" for r in rows)
    return dict(trace_id=last["trace_id"], mode=last["mode"],
                outcome="denied" if denied else last["status"] if last["event"]=="run" and last["status"]!="started" else "incomplete",
                providers=sorted({r["provider"] for r in models if "provider" in r}),
                model_calls=len(models), input_tokens=totals[0], output_tokens=totals[1],
                estimated_usd=estimate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--trace")
    parser.add_argument("--rates", type=Decimal, nargs=2, metavar=("INPUT", "OUTPUT"))
    args = parser.parse_args()
    if args.rates and any(not n.is_finite() or n < 0 for n in args.rates):
        parser.error("Use nonnegative USD rates per million tokens")
    files = sorted(ROOT.glob("*.jsonl"), key=lambda p:p.stat().st_mtime_ns)
    if not files:
        parser.error("Run isolated.launch check first")
    path = ROOT / (uuid.UUID(args.trace).hex+".jsonl") if args.trace else files[-1]
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    for r in rows:
        print(r["timestamp"], r["event"], r["status"], r.get("tool",""),
              r.get("provider",""), r.get("reason",""), r.get("elapsed_ms",""), "ms" if "elapsed_ms" in r else "")
    print(json.dumps(summary(rows, args.rates), indent=2))
