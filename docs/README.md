# FinResearch AI · Operations guide

Use the repository root and the same Python environment for every command.
The examples use a historical AAPL snapshot. Change the year to match your data.

| Task | Start here |
| --- | --- |
| Resume the isolated agent, restore variables or inspect audit events | [Agent runbook](agent_runtime.md) |
| Run tests without AWS or model credentials | [Security CI](../ci/STEP13.md) |
| Query a published price snapshot with analyst permissions | [Athena quick start](athena_agent.md) |
| Refresh prices and publish a new snapshot | [Refresh checklist](refresh.md) |
| Understand the Parquet layout and upload flags | [Market lake](market_lake.md) |
| Query Athena from Python | [Athena client](athena_client.md) |
| Diagnose missing prices, a failed query or an absent tool | [Troubleshooting](troubleshooting.md) |
| Reproduce a release check | [Verification record](verification.md) |

## Analyst path for historical prices

```mermaid
flowchart TD
    A[Market providers] --> B[Validation and SQLite upsert]
    B --> C[Yearly Parquet files]
    C --> D[S3 snapshot]
    D --> E[Athena]
    F[Glue table and partition rules] --> E
    G[Analyst MCP check] --> H[MultiServerClient]
    H --> I[Athena MCP server]
    I --> J[Boto3 client]
    J --> E
```

The batch runner updates local SQLite. Publishing creates a snapshot. Registering the
table makes the snapshot queryable. Setting ATHENA_TABLE selects it for the next process.
These are separate operations. An agent can return a valid answer from an old snapshot.

## What the fields mean

| Field | Interpretation |
| --- | --- |
| symbol, trade_date | One stored daily observation per ticker and trading date |
| source | Provider of the stored observation. The primary key excludes source |
| close_price | Athena client alias for the provider's close column |
| adj_close | Provider-adjusted close. May be null. Avoid adding dividends again to total returns derived from it |
| dividend, split_ratio | Optional corporate actions. A null alone cannot distinguish missing coverage from no event |
| fetched_at | Ingestion timestamp, separate from the trading date |
| trade_year | Partition derived from the S3 folder, represented as a string |
| table | Snapshot identifier needed to reproduce the result |

The database MCP server uses demo statements. Use the Athena tool for historical
prices. Snapshot data cannot establish a live quote. The current runner uses
ChatOpenAI. The isolated runtime uses a dedicated role and local JSONL audit files. See [Bedrock](bedrock.md) for the optional Nova Micro provider.
