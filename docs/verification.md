# Verification checklist

[Guide index](README.md) · [Live commands](athena_agent.md)

Run these tests in the project environment before publishing changes.

```bash
python -m pytest -q tests/test_lake.py tests/test_athena_client.py tests/test_athena_graph.py
python -m pytest -q
```

The focused tests use local fixtures, SDK stubs and a scripted model.
They cannot establish real AWS permissions or model tool selection.

## Live acceptance record

Copy this table into a private run log. The original local export had 10,132 rows
and six year partitions. Derive the expected values again for every new snapshot.

| Evidence | Expected | Observed |
| --- | --- | --- |
| Git commit and snapshot | Record both for reproducibility | |
| SQLite and Parquet | Equal row counts | |
| S3 objects | One Parquet object per exported year | |
| Athena | Same totals, year counts, dates and adjusted coverage | |
| CLI and MCP | Same snapshot and five AAPL rows for the sample year | |
| Agent trace | Correct tool, arguments, dates and source | |
| Demo regression | Original tools still work with Athena disabled | |

## Partition pruning experiment

Run the following in Athena twice on the same table, replacing SNAPSHOT with the
actual ID. For the second run uncomment the partition predicate. Disable result
reuse for the experiment. Compare grouped values, bytes scanned and engine time.
Use EXPLAIN to inspect partition selection. Small files may show little timing difference.

```sql
SELECT symbol, AVG(adj_close) AS mean_adjusted_close
FROM finresearch.prices_SNAPSHOT
WHERE trade_date >= DATE '2026-01-01'
  AND trade_date < DATE '2027-01-01'
  -- AND trade_year = '2026'
GROUP BY symbol
ORDER BY symbol;
```

For nonzero baseline bytes, calculate the observed reduction as
100 × (baseline bytes − filtered bytes) / baseline bytes.
Record actual observations only. Scan reduction alone does not establish billed savings.
