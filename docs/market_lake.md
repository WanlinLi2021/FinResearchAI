# Daily price snapshots

Run from the project root in the existing Python environment.

    python -m pip install -r requirements-lake.txt pytest
    python -m pytest tests/test_lake.py -q
    python -m market.lake

The exporter reads daily_prices in read-only mode. It builds a full in-memory snapshot,
including all sources. Each trade_year directory contains one Snappy Parquet file.
The partition column comes from the directory. The snapshot ID hashes file contents.
A changed fetched_at or writer version can produce a new full snapshot.
Keep generated data/market/lake files out of Git.

## Publish a snapshot

Use a dedicated private bucket in the same region as Athena. Set BUCKET to its bare name.
The first export with --bucket only generates SQL. Only --upload writes to AWS.

    export AWS_PROFILE="${PUBLISH_PROFILE:?Set a scoped publishing profile}" AWS_REGION=us-east-1
    aws sts get-caller-identity
    aws s3api head-bucket --bucket "$BUCKET"
    python -m market.lake --bucket "$BUCKET"
    python -m market.lake --bucket "$BUCKET" --upload --region "$AWS_REGION"

Use scoped S3 PutObject and GetObject access under finresearch/curated/daily_prices/v1/.
A conditional create prevents replacement. On a duplicate the writer checks SHA-256 metadata.
If interrupted, rerun with the same input. Wait for upload success before querying.
No raw JSON, reports or credentials are uploaded.

## Query

Use Athena in the same region, with an authorized workgroup and query results stored
outside the dataset, e.g. s3://YOUR-BUCKET/athena-results/. Configure a per-query scan
limit. Use AwsDataCatalog and run each statement in the printed SQL file separately,
in order. The CREATE statements require catalog permissions. The table uses integer
partition projection over the trade_year directories. No crawler or repair is needed.
Compare the first SELECT against local SQLite:

    SELECT symbol, source, count(*), count(adj_close), min(trade_date), max(trade_date)
    FROM daily_prices GROUP BY symbol, source ORDER BY symbol;

The second query restricts the scan to the latest year. Check bytes scanned in Athena.
Do not point a table at the parent of multiple snapshots, which duplicates history.
Each new snapshot creates a distinct table when you run the DDL. Review old tables,
objects and query results for retention costs. This lab does not schedule uploads,
delete objects, or provide incremental partition replacement.

See the [refresh checklist](refresh.md) for publication and rollback.
