# Local audit and AI usage

Rebuild with python -m isolated.launch build. Run check, research, review or demo
through isolated.launch. Each invocation gets a private ~/.finresearch/audit/<trace>.jsonl.
One CLI invocation corresponds to one request and session. STS uses fr-docker-<trace>.
No bucket permissions or writable host mounts added. Direct agents.run_agent bypasses
this local collector. Build events are excluded.

Use python -m isolated.audit_log for the latest run or --trace HEX_ID.
Optional --rates INPUT OUTPUT accepts USD per million tokens for a single model.
This is a linear planning estimate, excluding discounts, cached-token pricing,
retries and other service charges. Unknown usage or missing pricing yields null.
No model calls are made by check. Expected rejection probes do not fail the run.
The tool span covers invocation and result screening. Graph preflight precedes
execution authorization. Smoke probes can call dispatch directly.

Events are selected metadata only. Runtime stdout is buffered until Docker returns.
Event timestamps are UTC. Runtime spans are not a complete record of low-level calls.
Container termination may lose events. Console text, stderr and third-party tracing
are separate from JSONL. The host and image are trusted. Local logs have no central
retention, reviewer authentication, tamper resistance or crash durability guarantee.
Review and remove old traces per your retention policy. Do not commit personal logs.
