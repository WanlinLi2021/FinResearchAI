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
| Only three servers connect | Inspect ENABLE_ATHENA and entry point | Run the custom agents.run_agent entry point with ENABLE_ATHENA=1 |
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
