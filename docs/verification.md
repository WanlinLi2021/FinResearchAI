# Verification checklist

[Guide index](README.md) · [Live commands](athena_agent.md)

Run these tests in the project environment before publishing changes.

```bash
python -m pytest -q tests/test_lake.py tests/test_athena_client.py tests/test_athena_graph.py
python -m pytest -q
```

The focused tests use local fixtures, SDK stubs and a scripted model.
They cannot establish real AWS permissions or model tool selection.

## Agent security baseline · 2027-01-01

[Push run 1](https://github.com/WanlinLi2021/FinResearchAI/actions/runs/53244817426)
on `feature/agent-runtime-security`, commit `d3d6d6d4f5113f0c668162109ed98320a9c864b0`,
completed successfully. The job passed dependency installation, security tests,
the reviewed-context image build and the network-disabled smoke test.
The six suite minima were 10 identity, 11 isolation, 7 MCP, 16 governance,
6 audit and 6 policy contracts. Recheck [the manifest](../ci/security.py) after changes.

| Repeat on each candidate | Keep as evidence |
| --- | --- |
| `python ci/security.py` | Commit, passing counts and skipped tests (expected zero) |
| [CI workflow](../.github/workflows/security-regression.yml) | Run URL, commit and outcome |
| [Live check](agent_runtime.md) | Private trace ID, approved read, expected denials and four MCP sessions |
| Review refusal | Private trace, denied outcome and no model calls |
| Future provider test | Model, region, mock or live, tool selection and usage |

CI does not verify deployed permissions, live model access or branch protection.
Keep private traces outside Git.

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
