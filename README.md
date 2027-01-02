# FinResearch AI

A Python project for validating stock price data and controlling which financial research documents an AI agent can read.

**What works today** · Market data ETL, SQL queries over published snapshots, and a Docker-isolated LangGraph agent with restricted AWS access. The Amazon Bedrock adapter has offline tests. Live Nova Micro inference remains blocked by an account-level access error.

[Run the security tests](#offline-security-tests) · [Market data](#market-data) · [Agent runbook](docs/agent_runtime.md) · [Verification record](docs/verification.md) · [Roadmap](#roadmap)

## How access is separated

An analyst can query historical prices through Athena. The isolated agent can retrieve approved research by document ID. It cannot browse the bucket or read the underlying price partitions.

```mermaid
flowchart TD
    A["Daily prices"] --> B["Validate and store in SQLite"]
    B --> C["Publish partitioned Parquet to S3"]
    C --> D["Glue Data Catalog and Athena"]
    D --> E["Analyst queries"]
    F["Launcher with temporary STS credentials"] --> G["Non-root Docker container"]
    G --> H["LangGraph and tool policy checks"]
    H --> I["Research MCP tool"]
    I --> J["Approved S3 documents"]
```

## Evidence from development

- **Data quality** · A 100-row IBM sample produced 99 accepted records and one rejection. The [pipeline](market/pipeline.py) separates validation from [SQLite writes](market/sqlite_repository.py).
- **Live AWS checks** · All nine checks passed in a development run. The agent read an approved document. Requests for drafts, curated prices, Athena results and bucket listings were denied.
- **Container check** · The isolated runtime connected to three local MCP servers for finance, search and database queries.
- **Provider boundary** · The [provider adapter](agents/providers.py) builds Converse requests for Nova Micro. [Stubbed tests](tests/test_bedrock.py) check request handling without calling a live model.

## Offline security tests

In a clean Linux x86-64 environment with Python 3.12, run from the repository root. Dependency installation requires network access. The tests use no live AWS credentials.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r ci/security-requirements.txt
python -m pip check
python ci/security.py
```

The [GitHub Actions workflow](.github/workflows/security-regression.yml) also builds the Docker image and runs a smoke test with networking disabled. See the [CI guide](ci/STEP13.md) for platform notes.

## Current implementation

The table distinguishes working components from planned integrations.

| Component | Available today | Next integration |
| --- | --- | --- |
| [Market ETL](market/pipeline.py) | Yahoo Finance and Alpha Vantage daily prices, validation, snapshots and replay | Verify batch coverage and trading calendars |
| [Persistence](market/sqlite_repository.py) | Injectable repository and SQLite upserts keyed by symbol and trading date | Read-only market queries for MCP |
| [S3 storage](market/s3_storage.py) | Conditional JSON uploads, SHA-256 metadata and duplicate checks | Connect raw snapshots and reports to the pipeline and expose upload status |
| [MCP clients](mcp_clients/) and [servers](mcp_servers/) | Python stdio client, financial calculations, resources, prompts, search and demo financial statements | Keep the analyst Athena path separate from the isolated research runtime |
| [Agent](agents/run_agent.py) | LangGraph tool calling with a custom adapter and a separate official adapter implementation | Grounded research chat and scheduled research |
| [Agent security](docs/agent_runtime.md) | STS role checks, restricted Docker runtime, approved research MCP and local review | Model-provider authorization |
| [Audit](isolated/STEP12.md) | Local JSONL traces, latency and token estimates | Central retention and alerting |
| [Security CI](ci/STEP13.md) | Offline regression suites, Docker build and offline MCP smoke test | Maintain policy contracts when permissions change |
| [Tests](tests/) | Financial calculations, repository, pipeline and S3 tests including Botocore Stubber | Clean-install and end-to-end regression tests |

**Data paths.** The demo database serves synthetic statements from `financials.db`.
The market pipeline writes `market.db`. [Publish a snapshot](docs/market_lake.md)
to query historical prices through [Athena](docs/athena_agent.md). The isolated
agent reads approved Markdown and has no direct Athena access.

### Separate prototype and schema

The standalone Streamlit lab includes seven views, 20 candidate formulas, eight financial ratios and a simulated price panel. Chat and journal entries are placeholders. Prototype checks cover page loading, return alignment and selected formulas. They establish no live trading performance.

The proposed SQLite v1 schema has **34 tables and 49 foreign keys**. It passed creation and constraint smoke tests independently. Keep `research_v1.db` separate from the lab’s `research.db` and the existing market and demo databases. The old writer uses different tables. Migrate through a new repository adapter and reconcile one ticker before expanding.

## Local development

Run from the repository root. Python 3.12 is the development target.

```bash
conda create -n finresearch python=3.12
conda activate finresearch
python -m pip install -r requirements.txt
python -m pip install pandas requests yfinance
```

The current requirements file covers the original MCP demo. Additional packages for AWS and agent development include the following. For a clean Linux security test environment use [the pinned CI dependencies](ci/STEP13.md).

```bash
python -m pip install boto3 openai langchain-openai langchain-core langgraph langchain-mcp-adapters
python -m mcp_clients.test_client
python -m pytest tests -v
```

For interactive tool inspection, run `npx -y @modelcontextprotocol/inspector` with Node.js available.

Start with `python ci/security.py`. Follow the [runbook](docs/agent_runtime.md)
for Docker and live checks. Direct `agents.run_agent` requires the expected AWS
account, agent role and model key, and bypasses the host audit collector.

## Market data

Run commands from the repository root with the environment above active. For market data alone, install `python -m pip install pandas requests python-dotenv yfinance`. These commands write to local SQLite and JSON files. They require no AWS or OpenAI credentials.

### Download one symbol

Use Yahoo Finance for historical daily prices, adjusted closes, dividends and splits. No Alpha Vantage key is needed. Dates use **[start, end)**. The following command includes December 31, 2026 if the provider has published that session.

```bash
python -m market.pipeline --provider yahoo_finance --symbol AAPL \
  --start-date 2022-01-01 --end-date 2027-01-01
```

For recent IBM daily prices, set `ALPHA_VANTAGE_API_KEY` in your local environment or untracked `.env` file. Omitting the provider uses the original Alpha Vantage snapshot format.

```bash
python -m market.pipeline --symbol IBM
```

For a bounded Alpha Vantage request, add `--provider alpha_vantage` and both date flags. The adapter checks whether the returned history spans the requested range. Use Yahoo Finance if the requested history exceeds that coverage. The current Alpha Vantage adapter leaves adjusted closes, dividends and splits null.

**Choose one source per symbol and date.** SQLite keys rows by `(symbol, trade_date)`. A newer single-symbol load can replace another source’s values, including adjusted prices. Repeating a load updates matching keys without adding duplicates.

### Download multiple symbols

**Prerequisite:** The optional batch runner requires `market/batch_pipeline.py` from the batch patch. Check availability with `python -m market.batch_pipeline --help`. If the module is missing, use this shell loop from the repository root for a sequential backfill. It uses the single-symbol writer, so check existing sources first.

```bash
for ticker in AAPL MSFT NVDA AMD AVGO; do
  python -m market.pipeline --provider yahoo_finance --symbol "$ticker" \
    --start-date 2022-01-01 --end-date 2027-01-01 || echo "Failed $ticker" >&2
done
```

With the batch runner installed, choose **one** of the following commands. The Yahoo-only `technology` preset contains AAPL, MSFT, NVDA, AMD and AVGO. Use `--symbols` to select your own list.

```bash
# Fixed five-year backfill
python -m market.batch_pipeline --universe technology --workers 3 \
  --start-date 2022-01-01 --end-date 2027-01-01

# Rolling five-year backfill for selected symbols
python -m market.batch_pipeline --symbols GOOGL META AMZN --years 5
```

Use one batch process per database. The default is three workers (range 1–8). Workers share a one-second interval between provider call starts. Wrapped download exceptions receive up to three attempts with one- and two-second waits. A failed symbol does not stop the rest. The batch refuses to overwrite another provider in the requested window. It exits with code 1 if any symbol fails.

### Update daily and retry failures

```bash
python -m market.batch_pipeline --universe technology --incremental
```

The default window spans five years ending **before today in New York**. To include a completed session, set `--end-date` to the following day. Use either `--years` or `--start-date`. To keep a fixed historical baseline, pass the original start date on each run.

For each symbol, the runner reads the latest stored date within the window and rechecks the previous seven calendar days plus that date. Changed or missing overlapping adjusted closes trigger a refresh of the requested window. New symbols and insufficient starting coverage also trigger a backfill. Older gaps and revisions outside the overlap can go undetected. Periodically rerun without `--incremental` and check against a trading calendar.

Read the JSON path printed at batch completion. Check `failed`, then inspect each result’s `status`, `error` and `provider_calls`. Retry only failed symbols using the original dates, for example:

```bash
python -m market.batch_pipeline --symbols NVDA --workers 1 \
  --start-date 2022-01-01 --end-date 2027-01-01
```

### Inspect outputs and replay offline

| Local path | Contents |
| --- | --- |
| `data/market/market.db` | Daily prices in `daily_prices` |
| `data/market/raw/IBM/<run_id>.json` | Legacy Alpha Vantage response snapshot |
| `data/market/raw/AAPL/standardized/<run_id>.json` | Normalized provider records and rejection metadata |
| `data/market/reports/<symbol>/<run_id>.json` | Rejected rows for a run |
| `data/market/reports/batch/<timestamp>.json` | Batch summary and per-symbol results |

Replace `RUN_ID` with the saved filename stem. Replay uses the original fetch timestamp and writes through the same SQLite upsert. Omit provider and date options.

```bash
python -m market.pipeline --symbol AAPL --replay data/market/raw/AAPL/standardized/RUN_ID.json
```

Run `sqlite3 data/market/market.db` and paste this query:

```sql
SELECT symbol, source, COUNT(*) AS rows_stored,
       MIN(trade_date) AS first_day, MAX(trade_date) AS last_day,
       COUNT(adj_close) AS adjusted_rows,
       COUNT(dividend) AS dividend_events, COUNT(split_ratio) AS split_events
FROM daily_prices
GROUP BY symbol, source
ORDER BY symbol, source;
```

Compare counts before and after repeating the same fixed window. With unchanged inputs, the stored count should remain stable. The pipeline’s `valid_rows` covers the current run, while `database_rows` counts the entire symbol history. Equal counts alone cannot establish that every trading session is present.

## Product scope

The following sections describe the proposed product. For working features, see [Current implementation](#current-implementation).

### A research session in v1.0

> Alpha #6 moved into the top 5% today. Has it worked over five trading days in technology stocks? Did any company filings coincide with the move?

1. Open the alert to see the ticker, signal date, factor version, percentile and data freshness.
2. Inspect the formula, historical values, eligible universe, rolling Rank IC and quantile returns.
3. Ask the assistant to compare the result with earlier periods and retrieve relevant disclosures. The answer distinguishes measured changes, management explanations and hypotheses.
4. Save a proposed test to the research journal. Later, compare the result with the original hypothesis, including negative findings.

### Coverage and data

| Data | v1.0 target | Update policy |
| --- | --- | --- |
| US equities | Start with 10 technology stocks, then 30. Expand toward 80–150 across technology and healthcare. Prioritize technology if the combined list exceeds 150. | Version membership, eligibility criteria and effective dates |
| Daily prices | Target 2022–2026 plus 20 prior trading sessions for warm-up. Use completed sessions only. Preserve raw OHLCV, adjustment policy, dividends and splits. | Backfill once, then ingest each trading day and replay corrections |
| Company fundamentals | Selected annual statements from SEC EDGAR, with period, filing date, accession number, units and revisions | Refresh on new filings and amendments |
| News and filings | Relevant events, publication timestamps and source links | Retrieve on demand or on publication, subject to data rights |
| Research records | Factor values, matured outcomes, alerts, briefings, proposals and experiment results | Append dated records and retain revisions |

Historical coverage, adjustment quality, API quotas and storage rights must be checked before scaling. Label fixed present-day cohorts as exploratory when historical membership is unavailable.

**Planned research universe** · AAPL, MSFT, NVDA, AMD, INTC, QCOM, TXN, IBM, ORCL and ADBE. Validate IBM first. Expand with AVGO, MU, AMAT, LRCX, KLAC, ADI, MCHP, NXPI, ON, MPWR, CRM, NOW, INTU, CSCO, ANET, PANW, FTNT, CDNS, SNPS and ACN.

Use 2022–2024 for development and 2025 for validation. Reserve unseen 2026 observations for a single final test. Exclude labels crossing split boundaries. If a period influenced selection, label it exploratory.

### Factor library and evaluation

The pilot covers **20 Alpha101 candidates**. Start with **#6, #12, #13, #33, #54 and #101**. The remaining candidates are #2, #3, #4, #14, #15, #16, #20, #22, #23, #26, #38, #40, #44 and #53. Selection reflects data availability and diversity. Predictive value remains an empirical question.

- Cover momentum, reversals, price–volume relationships, volatility, liquidity and intraday range. Register each formula, explanation, version, inputs, lookback, missing-data policy and verification status.
- Test rolling operations within each ticker and cross-sectional ranks within each trading date. Protect input data from mutation. Label approximations explicitly. OHLC4 cannot substitute for true VWAP without changing the factor definition.
- Compute daily cross-sectional Spearman Rank IC between factor scores and forward returns over 1, 5 and 10 trading days. For close-derived signals, use the next eligible open as the entry reference and document exit timing. Leave immature outcomes pending.
- Track coverage, rolling IC, ICIR, decay, quantile spreads, turnover, correlations and sector stability. Show sample counts and flag insufficient history. Evaluate costs and slippage before reporting simulated strategy performance.
- Reserve chronological holdouts, separate overlapping label windows at split boundaries and record all variants tried. Compare results with simple baselines. Retain weak and retired factors in the research record.

Add revenue growth, gross and operating margins, ROE, current ratio, debt-to-equity, free cash flow margin and accruals as fundamental context. Use only disclosures available at the research timestamp. Flag missing or incomparable items and reconcile accounting totals before interpretation.

### Dashboard and alerts

Prototype in **Streamlit + Plotly**. Keep calculations in reusable Python services so **FastAPI + React + TypeScript (Vite, MUI and Recharts)** can serve the final interface.

| View | What the user can do |
| --- | --- |
| Market overview | Check freshness, sector moves, coverage and the daily briefing |
| Stock explorer | Align prices, volume, factor changes, statements and news on one timeline |
| Factor library | Read formulas, assumptions and examples, then ask about a selected factor |
| Factor evaluation | Compare rolling IC, distributions, decay, correlations and quantile charts by period and universe |
| Signal monitor | Inspect unusual volume, percentile crossings, factor deterioration, new filings and data failures |
| Research chat | Ask follow-up questions with the selected ticker, factor and date in context |
| Research journal | Search briefings, review proposals and record experiment outcomes |

Start with in-app alerts. Record rule, threshold, observation, timestamp and evidence. Deduplicate repeated events, apply cooldowns and suppress market conclusions on stale inputs.

## Proposed architecture

Target flow for v1.0. The current implementation table identifies the pieces already available.

```mermaid
flowchart TD
    A[Historical backfill] --> C[Validate and archive]
    B[Daily market and filing updates] --> C
    C --> D[(S3 raw snapshots and reports)]
    C --> E[(Validated research data)]
    E --> F[Update factors and mature outcomes]
    F --> G[Evaluate factors and detect signals]
    G --> H[Dashboard and alerts]
    G --> I[Read-only MCP research tools]
    E --> I
    J[User chat] --> K[LangGraph coordinator]
    I --> K
    G --> L[Daily quality gate]
    L --> K
    K --> M[Verify calculations and sources]
    M --> N[(Research journal)]
    N --> H
    N --> O[Approve and redact]
    O --> P[S3 research documents]
    P --> Q[Bedrock Knowledge Bases]
    Q --> R[Filter by date and evidence status]
    R --> K
```

### Snapshot policy

Ingest new observations incrementally. For the pilot, recompute the full research snapshot and publish only a successful run. Select one dataset and run per query to prevent double counting. Retry with the same run key. Give corrections a new run and preserve the input manifest. Advance the checkpoint only after reconciliation. Compare any later windowed update against full replay.

### Daily processing

1. Schedule after market close using the trading calendar. Record run ID, source timestamps and expected symbols. Retry transient errors and isolate failed symbols.
2. Save immutable inputs and quality reports in S3. Upsert validated rows into SQLite locally. Recompute affected windows when history changes. Recalculate cross-sectional ranks for affected dates.
3. Update signals, settle eligible forward returns and refresh evaluation metrics. A rerun must not duplicate rows, alerts or journal entries.
4. Run the daily assistant only after checking freshness and coverage. Mark incomplete runs and show missing inputs. Archive the briefing and proposals separately, including a reason when no new proposal is warranted.

Use **EventBridge Scheduler, Lambda and CloudWatch** for scheduled work within runtime and budget constraints. A cloud job must read durable cloud data independently of local SQLite. Partitioned Parquet and Athena are available for manually published snapshots.

### Two agent workflows

- **Interactive research.** A LangGraph coordinator delegates to quantitative, financial and news tools through MCP. Python and SQL calculate results. The assistant cites data dates, formulas and source documents, and says when evidence is insufficient.
- **Daily research.** Review new signals, user interests, prior studies and rejected ideas. Save a dated summary of changes and a separate list of testable proposals. Each proposal includes rationale, inputs, horizon, baseline, validation plan and status.
- **Memory and verification.** Keep user-approved preferences separate from opinions, hypotheses and verified findings. Retrieve relevant prior work, preserve negative results and allow corrections. Use filing retrieval with section-level citations. Treat retrieved text as untrusted input.
- **Controls.** Allowlist tools, validate parameters, bound agent loops and log tool outcomes without secrets. Check numerical consistency, citation support and duplicate suggestions. Keep research records private.

### Model integration

The [provider factory](docs/bedrock.md) defaults to OpenAI. The optional Nova Micro adapter targets Bedrock Converse in us-east-1. Live inference is pending verification. LangGraph controls execution and MCP exposes approved tools. The design uses application-managed agents. Test each model’s tool support before enabling it.

The first prototype uses a read-only SQL evidence packet with dates and source IDs. A market analyst drafts an answer. A second model call reviews claims against that packet. Python independently checks numbers. On missing or conflicting evidence, return a qualified answer or flag the run for review. Record provider, model ID, region, latency, token usage, prompt version and redacted tool outcomes.

## Planned research memory

**Design goal** · A researcher asking “Have we tested Alpha #6 in volatile markets?” should see the prior experiment, its limits and any negative result. A recurring hypothesis must never gain credibility simply because it appeared in many summaries.

| Question | Authoritative source | Retrieval rule |
| --- | --- | --- |
| What was the five-day Rank IC? | SQL evaluation rows | Select the dataset, successful run, factor version and matured horizon |
| Why did we investigate this pattern? | Dated briefings and proposals | Label observations and hypotheses explicitly |
| What did the test establish? | Experiment results and reviewed findings | Link the original run, sample, baseline and verdict |
| What does the user want to explore? | Approved preferences and conversation insights | Keep raw chats private and allow corrections |

### Write and retrieve

1. **Archive.** After data quality checks, save a daily briefing and separate proposals in SQL. Track proposals through experiments, results and review. Allow supported, rejected and inconclusive outcomes. Retain the original evidence and revisions.
2. **Publish selectively.** Export approved, redacted Markdown under `finresearch/research/approved/` in the private S3 bucket. Use separate prefixes for summaries, proposals, results, findings and approved insights. Keep external filings and news distinguishable from internal analysis.
3. **Index.** Pair each document with a `.metadata.json` sidecar containing document ID, type, revision, source ID, available time, factor version, universe, status and access scope. Trigger incremental synchronization with `StartIngestionJob`. Check completion and retrieval before marking a revision searchable.
4. **Retrieve.** Filter by access scope, point-in-time availability and evidence status before generation. Recheck approval and supersession in SQL. Use relevant successes and failures as dynamic few-shot examples. Cite evidence IDs and distinguish retrieved ideas from measured results.
5. **Correct.** Revoke outdated material in SQL immediately, update or remove its S3 object, sync again and test that stale content no longer appears. When retrieval fails, report the gap and use verified SQL evidence only.

This workflow updates external memory without retraining model weights. A proposed v1.1 `knowledge_documents` registry would track source records, hashes, S3 URIs, approvals, ingestion job IDs and sync errors. It is outside the frozen 34-table schema.

**Cost controls** · Check regional model availability, inference, embedding, vector storage, query and logging charges against the monthly USD 10 planning budget. Cap requests and output tokens. Start with local retrieval if a managed index is too expensive. Keep credentials and raw prompts out of logs.

## Roadmap

Security Steps 1–13 have a separate [verification record](docs/verification.md).
Step 14 adds a Bedrock adapter. Live account acceptance and product milestones require separate evidence. Step numbers and calendar days use separate sequences.

Dates are planning targets. Check boxes only after demonstrating the stated outcome.

### M1 · Research MVP

- [ ] **Dec 30 · D9** — Combine single-stock replay and ten-stock backfill. Record actual coverage, corporate actions, S3 reconciliation and retry gaps.
- [ ] **Deferred to Step 14 · original D10 target** — Exercise Bedrock Converse with Boto3, run the analyst and verifier, and export a structured briefing and proposal ready for later indexing.
- [ ] **Jan 1–3 · D11–13** — Validate six factors, mature return labels and replay a daily update. Rerun the assistant on refreshed evidence.
- [ ] **Jan 4 · D14** — Review commits, tests, sample outputs and redacted model usage. Distinguish mock tests from live Bedrock calls.
- [ ] Run one ticker through ingestion, SQLite and S3. Replay the snapshot and verify idempotency.
- [ ] Confirm a historical data source and build a pilot panel with documented gaps and adjustments.
- [ ] Verify six starter factors against small hand-calculated examples and compute initial Rank IC.
- [ ] Answer a real factor query through MCP and reconcile the response with SQL. Add a simple Streamlit view if time permits.

### M2 · Daily monitoring

- [ ] Automate daily updates, failure reporting, replay and incremental factor calculations.
- [ ] Validate the 30-stock panel and 20 candidates before expanding toward 80–150 stocks. Report unavailable inputs and limitations.
- [ ] Deliver interactive factor charts, horizon comparisons, data quality indicators and deduplicated alerts.

### M3 · Research assistant

- [ ] Connect financial facts, filings and relevant news to stock views and evidence-backed chat.
- [ ] Archive daily summaries and proposals. Retrieve prior research and distinguish hypotheses from verified results.
- [ ] Track experiments by dataset, universe, factor version, time split, parameters, outcome and limitations.

- [ ] Extend the D10 workflow with MCP tools, filtered knowledge retrieval, source verification and approved long-term memory. Test a rejected hypothesis and a superseded finding.

### M4 · Web product

- [ ] Expose shared research services through FastAPI and connect the web dashboard, chat and journal.
- [ ] Verify repeatable setup, automated tests, deployment configuration and an end-to-end demonstration.

## Release checks

- [x] **Security baseline.** [CI run 1](https://github.com/WanlinLi2021/FinResearchAI/actions/runs/53244817426) passed the regression suite, image build and offline smoke test at `d3d6d6d`. Recheck on each candidate.

- [ ] **Data integrity.** A failed or repeated run is observable and recoverable. Replaying the same snapshot produces consistent results.
- [ ] **Research integrity.** A historical evaluation excludes future disclosures and immature labels. Results identify the universe, horizon, sample size and assumptions.
- [ ] **User workflow.** Follow an alert to a chart, ask a question, verify its sources and save a research proposal.
- [ ] **Daily archive.** Retrieve a prior briefing, proposal and outcome by date. An incomplete day cannot silently appear complete.

### Maintaining this README

Update the implementation table, milestone checkboxes, review date and runnable commands with each feature. Link the relevant test or example when closing an item. Move delayed work forward explicitly and keep experimental results separate from product claims.

**Later research** may include LightGBM, SHAP, walk-forward validation, automated experiments and paper trading. Live order execution is outside v1.0.

## References

- [Amazon Bedrock Converse](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html)
- [Knowledge base synchronization](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-data-source-sync-ingest.html)
- [Retrieval filters](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_agent-runtime_RetrievalFilter.html)

- [Zura Kakushadze, 101 Formulaic Alphas](https://arxiv.org/abs/1601.00991)
- [SEC EDGAR data APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
- [Alpha Vantage documentation](https://www.alphavantage.co/documentation/)

FinResearch AI supports research and education. Signals flag questions for investigation. Historical performance does not establish future profitability.
