# Troubleshooting by symptom

[Guide index](README.md) · [Session setup](athena_agent.md)

Stop at the first failing layer. Do not upload a second snapshot just to diagnose a query.

| Symptom | Check | Recovery |
| --- | --- | --- |
| Bucket in DDL does not exist | Compare actual SQL LOCATION with the upload output | Use the generated SQL for that ID. Remove example bucket names and literal shell variables from console SQL |
| Table exists but returns zero rows | Check the exact snapshot folder, trade_year range, ticker, year and Glue location | Query grouped counts first. CREATE IF NOT EXISTS leaves existing table settings unchanged |
| Athena returns older prices | Compare ATHENA_TABLE with the uploaded snapshot | Register and verify the new table, then restart the MCP host |
| Output location error | Inspect the selected workgroup and ATHENA_OUTPUT | Use an approved result prefix separate from the Parquet data |
| Access denied | Identify the failed service and actual profile | Check scoped Glue, Athena, S3 and applicable KMS access with the account owner |
| CLI works but MCP fails | Confirm the same environment and repository root | Export profile and table before starting the host. Check the CLI directly for a detailed error |
| Three connection lines in check | Research uses an in-memory session | Look for the final four-server PASS |
| Identity guard blocks startup | Check trusted account and role | Use the [launcher](agent_runtime.md), keep Athena on its own profile |
| Docker socket missing | Check context and server status | Start the trusted local engine and wait for docker info |
| Ambiguous Dockerfile source | Check the gzip archive in isolated/launch.py | Use mode w:gz and rebuild through the launcher with the approved file list |
| Document unavailable | Check ID, prefix, digest and LF endings | Verify the reviewed bytes. Never silently replace a trusted digest |
| Missing runtime event | Check image age and container exit | Rebuild after code changes and inspect stderr locally |
| Missing Step 12 tests in CI | Check tracked audit files | Commit the missing modules and tests without lowering suite minimums |
| Budget exhausted | Count tool attempts in this client instance | Reduce the requested tickers. Diagnose earlier failures before retrying |
| Query timeout | Read the query ID from the CLI | Check execution state and cancellation before submitting another query |
| Repeated rows in Athena | Inspect table LOCATION and objects per year | Point the table at one snapshot only. Compare grouped counts with SQLite |

## Inspect the actual query

For a failed CLI or console query, paste its execution ID when prompted.

```bash
printf 'Query ID > '
read -r QID
aws athena get-query-execution --region "$AWS_REGION" \
  --query-execution-id "$QID" \
  --query 'QueryExecution.{SQL:Query,State:Status.State,Reason:Status.StateChangeReason,Bytes:Statistics.DataScannedInBytes}'
```

Review locally. SQL, query results and trace output can expose private details.
Redact account identifiers, bucket paths and sensitive inputs before sharing logs.
