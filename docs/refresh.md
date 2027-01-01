# Refresh, publish and switch snapshots

[Guide index](README.md) · [Market lake details](market_lake.md)

## 1. Update local data

For an initial five-year sample run the first command. For regular updates run
the second. Start is inclusive and end is exclusive. The default end excludes
today in New York. A rolling five-year window can span six calendar years.

```bash
python -m market.batch_pipeline --universe technology --workers 3 \
  --start-date 2022-01-01 --end-date 2027-01-01
python -m market.batch_pipeline --universe technology --incremental
```

Use one batch per SQLite database. The preset covers AAPL, MSFT, NVDA, AMD and
AVGO. The Yahoo batch guards against other sources in the selected window.
Inspect the printed JSON report in data/market/reports/batch before publishing.
Retry a failed symbol with the same dates, for example:

```bash
python -m market.batch_pipeline --symbols NVDA --workers 1 \
  --start-date 2022-01-01 --end-date 2027-01-01
```

The seven-day overlap helps detect adjusted-price changes. Older isolated gaps can
escape detection. Periodically compare with an exchange calendar. The lake export
includes all daily_prices rows, even those outside the latest batch window.

## 2. Capture a baseline and export

Pause writers until the upload finishes. Record the current ATHENA_TABLE for rollback.

```bash
echo "${ATHENA_TABLE:-no previous table}"
sqlite3 -readonly data/market/market.db <<'SQL'
SELECT COUNT(*) FROM daily_prices;
SELECT symbol, source, COUNT(*), COUNT(adj_close), MIN(trade_date), MAX(trade_date)
FROM daily_prices GROUP BY symbol, source ORDER BY symbol, source;
SELECT substr(trade_date,1,4), COUNT(*) FROM daily_prices GROUP BY 1 ORDER BY 1;
SQL
python -m market.lake
```

Compare the export count and partition count with SQLite. Verify the bucket,
profile and region before the next step. No new bucket is needed.

## 3. Publish and register

```bash
aws sts get-caller-identity
aws s3api head-bucket --bucket "${BUCKET:?Set BUCKET first}"
python -m market.lake --bucket "$BUCKET" --profile "${AWS_PROFILE:?Set profile}" \
  --region "${AWS_REGION:?Set region}" --upload
```

This re-exports all rows. Use the ID from the successful upload. Read SNAPSHOT
from the terminal prompt below by pasting only the 20 hexadecimal characters.

```bash
printf 'Snapshot ID > '
read -r SNAPSHOT
aws s3 ls "s3://$BUCKET/finresearch/curated/daily_prices/v1/${SNAPSHOT:?}/" \
  --recursive --summarize
cat "data/market/lake/athena_${SNAPSHOT}.sql"
```

Expect one Parquet object per year. In the Athena editor select AwsDataCatalog
and the intended workgroup. Run the generated statements separately in order.
Check the external table LOCATION against the exact uploaded prefix. The result
prefix belongs outside the dataset. Never point the table at the parent of all snapshots.

## 4. Reconcile before switching

Use the generated grouped SELECT to compare each symbol and source with the
baseline. To print a partition check for the selected snapshot, run this in the
terminal and paste its output into Athena.

```bash
echo "SELECT trade_year, count(*) AS n FROM finresearch.prices_${SNAPSHOT}
GROUP BY trade_year ORDER BY trade_year"
```

With the result settings from the [quick start](athena_agent.md), test the candidate
in a single process before updating your shell.

```bash
ATHENA_TABLE="prices_$SNAPSHOT" python -m market.athena_client count
```

Stop on any unexplained discrepancy. Once counts agree, switch and restart the host.

```bash
export PREVIOUS_TABLE="${ATHENA_TABLE:-}"
export ATHENA_TABLE="prices_$SNAPSHOT"
python -m mcp_clients.check_athena
```

If you persist configuration, update the untracked .env too. To roll back, restore
the previous verified table in both places and restart the host. Keep its S3 objects
and Glue table until verification is complete. Reusing the same snapshot is safe
when checksums match. Changes to fetched_at alone can produce a different snapshot.
