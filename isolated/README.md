# Local isolated agent

[Current runbook](../docs/agent_runtime.md) · [Audit](STEP12.md) · [CI](../ci/STEP13.md)

Run from the project root with Python 3.12, boto3 >=1.36,
pytest and trusted local Docker Desktop. Inspect docker context before use.
Use only reviewed source and a locally built image. Rebuild after edits.
The image uses dependency ranges, not a reproducible production lock.

Set FINRESEARCH_ACCOUNT_ID to the trusted twelve-digit account, AWS_REGION
to the bucket region, BUCKET_NAME to the lake and APPROVED_KEY to the Step 6
approved Markdown test key. Keep these outside Git.

    python -m pytest -q tests/test_agent_identity.py tests/test_isolated_runtime.py
    python -m isolated.launch build
    python -m isolated.launch check

Check verifies STS, reads the approved fixture, expects denied listing and
connects to three stdio servers plus the in-memory research server. No model key is used.
Optional demo requires an exported OPENAI_API_KEY and invokes a paid model
with synthetic data. Search corpus is empty. No Athena server is included.

    python -m isolated.launch demo

The host uses ostrich only to request and verify a 900-second session.
The launcher passes session secrets over stdin. No AWS host profile,
volume or .env is supplied. The factory snapshots credentials and returns
only a bounded Markdown reader. Step 10 exposes it through the research MCP tool.
The credential snapshot expires without refresh. Relaunch for a new run.
Do not put real research into the check fixture. Docker daemon, host,
image, dependencies and running process must be trusted. Network egress
is not filtered. Processes inside one container share a trust boundary.
Use a separate container for untrusted MCP servers.
