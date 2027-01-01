# Athena snapshot reader

Run from the repository root. Install boto3, python-dotenv, pytest and mcp>=1,<2.
Use the same region and identity as your Athena console. Use an existing workgroup
with a scan limit. In a shell, set AWS_PROFILE, AWS_REGION, ATHENA_WORKGROUP
(default primary), ATHENA_TABLE (the unqualified prices_<20 hex digits> name).
Set ATHENA_OUTPUT to the approved S3 result prefix ending in a slash.
If omitted, FINRESEARCH_BUCKET or BUCKET supplies the athena-results/ prefix.
Unset both bucket variables and ATHENA_OUTPUT for workgroup-only configuration.
Do not commit credentials. Pin a new table after publishing each snapshot.

    python -m pytest tests/test_athena_client.py -q
    python -m market.athena_client count
    python -m market.athena_client prices AAPL --year 2026 --limit 5

Python example

    from market.athena_client import AthenaPrices
    client = AthenaPrices.from_env()
    report = client.prices("AAPL", 2026, 5)
    print(report["rows"], report["scanned_bytes"])

An empty list means no matching records. Prices describe the selected historical
snapshot, not a live quote. A row limit does not cap scanned bytes. The 60-second
polling budget excludes submission, network delays and result retrieval.
On timeout check the returned query ID in Athena to verify cancellation.

## Optional agent integration

Launch with the same interpreter from the repository root via stdio.
Pass the environment explicitly from your MCP host, including the profile,
region, table, workgroup and result configuration. Use a dedicated least-privilege
role for the agent. Scope Athena execution and cancellation to the workgroup,
Glue reads to the catalog/database/table, S3 reads to the snapshot and read/write
access to a dedicated result prefix. Include necessary bucket and KMS permissions.
Restrict access to result files. The fixed templates are not an IAM boundary.

    python -m mcp_servers.athena_server

Register only get_market_prices in the host allowlist after a live CLI check.
Example arguments are {"symbol":"AAPL","year":2026,"limit":5}.
Enforce a tool-call budget in the host. Each call starts a new query.
The server is independent of the demo database server and does not auto-register.
