# Query a published snapshot

[Guide index](README.md) · [Troubleshooting](troubleshooting.md)

## Restore the session

Use the environment that passed the local tests. Replace the example profile and
region if needed. For an SSO profile with an expired session, run
`aws sso login --profile "$AWS_PROFILE"`.

```bash
conda activate finresearch
export AWS_PROFILE="${ANALYTICS_PROFILE:?Set a scoped analyst profile}" AWS_REGION=us-east-1
export ATHENA_WORKGROUP=primary
aws sts get-caller-identity
aws glue get-tables --database-name finresearch --region "$AWS_REGION" \
  --query 'TableList[].Name' --output table
```

Choose the table matching your successful upload. The hash does not sort by time.
The example below selects the original development snapshot. Replace the ID if needed.

```bash
export SNAPSHOT=ad3ea0b02c55b2222bea
export ATHENA_TABLE="prices_$SNAPSHOT"
aws glue get-table --database-name finresearch --name "$ATHENA_TABLE" \
  --region "$AWS_REGION" --query 'Table.StorageDescriptor.Location' --output text
```

Verify the location ends with the selected snapshot ID and a slash.
Use your authorized result prefix. For the original same-bucket setup, first set
BUCKET to the bare bucket name used during upload, then run the following.

```bash
export ATHENA_OUTPUT="s3://${BUCKET:?Set BUCKET first}/athena-results/"
```

For workgroup-managed results see [client configuration](athena_client.md).
Keep credentials outside Git. A Python .env file does not set variables in your shell.

## Test one boundary at a time

Live queries can incur AWS charges. Both checks below use a separate,
authorized analytics profile and do not invoke a model.

```bash
# 1. Boto3 only
python -m market.athena_client count
python -m market.athena_client prices AAPL --year 2026 --limit 5

# 2. stdio transport, tool discovery and one real query, without an LLM
python -m mcp_clients.check_athena

```

Compare dates and close_price values across both paths. The standalone check
uses AAPL in 2026 and fails on empty results. Use the CLI with another ticker
and year if needed.

The isolated agent role denies Athena and Glue. Setting ENABLE_ATHENA does
not grant access, and the guarded Agent rejects developer identities. Keep
Athena in the analyst process until a separately authorized integration exists.
See the [agent runbook](agent_runtime.md).

## How routing works

| Entry point | Servers | Expected behavior |
| --- | --- | --- |
| MultiServerClient() | Finance, search, database | Existing demo workflow |
| MultiServerClient(athena_only=True) | Athena | Isolated connectivity check |
| MultiServerClient(athena=True) | All four | Seven allowed tools in the current setup |

The custom adapter maps get_market_prices to athena__get_market_prices.
Inputs are symbol, year and limit (1–100). The host sets the table. Each client
instance allows three Athena attempts, including failed requests. The CLI exposes
query_id. The MCP response retains table, rows, scanned_bytes and engine_ms.
Running the server module alone waits for an MCP host on stdin.

The isolated check connects finance, search, database and in-memory research.
The four servers in the analyst adapter example instead include Athena.
