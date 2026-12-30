# FinResearch AI

**Quantitative research and market monitoring with an AI research assistant**

FinResearch AI helps an individual researcher answer three questions after the market closes. What changed today? Which signals have held up on unseen data? What should I investigate next?


**Status** · In development · v1.0 is the product plan · Last reviewed 2026-12-29

[Current implementation](#current-implementation) · [Local development](#local-development) · [Product scope](#product-scope) · [Architecture](#architecture) · [Roadmap](#roadmap) · [Release checks](#release-checks)

## Current implementation

Baseline reviewed at [16360e6](https://github.com/WanlinLi2021/FinResearchAI/commit/16360e6d2879bc3a465341b26b1a4793965af0fa). The table describes code present at that revision. The roadmap tracks end-to-end delivery.

| Component | Available today | Next integration |
| --- | --- | --- |
| [Market ETL](market/pipeline.py) | Single-symbol Alpha Vantage OHLCV ingestion, local JSON snapshots, replay, validation and rejection reports | Isolate malformed rows, retain all-rejected reports and support batches |
| [Persistence](market/sqlite_repository.py) | Injectable repository and SQLite upserts keyed by symbol and trading date | Read-only market queries for MCP |
| [S3 storage](market/s3_storage.py) | Conditional JSON uploads, SHA-256 metadata and duplicate checks | Connect raw snapshots and reports to the pipeline and expose upload status |
| [MCP clients](mcp_clients/) and [servers](mcp_servers/) | Python stdio client, financial calculations, resources, prompts, search and demo financial statements | Connect real prices and factor results |
| [Agent](agents/run_agent.py) | LangGraph tool calling with a custom adapter and a separate official adapter implementation | Grounded research chat and scheduled research |
| [Tests](tests/) | Financial calculations, repository, pipeline and S3 tests including Botocore Stubber | Clean-install and end-to-end regression tests |

**Important distinction.** The existing database server reads sample statements from `financials.db`. The price pipeline writes to `market.db`. Running the agent does not yet query those prices. The current market CLI saves files locally. S3 integration is the next task.

## Local development

Run from the repository root. Python 3.12 is the development target.

```bash
conda create -n finresearch python=3.12
conda activate finresearch
python -m pip install -r requirements.txt
```

The current requirements file covers the original MCP demo. Additional packages for AWS and agent development include the following. Compatible versions and a clean install still need verification.

```bash
python -m pip install boto3 openai langchain-openai langchain-core langgraph langchain-mcp-adapters
python -m mcp_clients.test_client
python -m pytest tests -v
```

For interactive tool inspection, run `npx -y @modelcontextprotocol/inspector` with Node.js available.

Set `ALPHA_VANTAGE_API_KEY` for live prices and `OPENAI_API_KEY` for the agent. Keep credentials outside version control. Use a scoped AWS profile for separate live S3 tests.

```bash
python -m market.pipeline --symbol IBM
# Replace the path with a matching snapshot from a previous run.
python -m market.pipeline --symbol IBM --replay data/market/raw/IBM/RUN_ID.json
python -m agents.run_agent
```

## Product scope

### A research session in v1.0

> Alpha #6 moved into the top 5% today. Has it worked over five trading days in technology stocks? Did any company filings coincide with the move?

1. Open the alert to see the ticker, signal date, factor version, percentile and data freshness.
2. Inspect the formula, historical values, eligible universe, rolling Rank IC and quantile returns.
3. Ask the assistant to compare the result with earlier periods and retrieve relevant disclosures. The answer distinguishes measured changes, management explanations and hypotheses.
4. Save a proposed test to the research journal. Later, compare the result with the original hypothesis, including negative findings.

### Coverage and data

| Data | v1.0 target | Update policy |
| --- | --- | --- |
| US equities | Start with 10–30 technology stocks. Expand toward 80–150 across technology and healthcare. Prioritize technology if the combined list exceeds 150. | Version membership, eligibility criteria and effective dates |
| Daily prices | Start with 3–5 years where available. Preserve raw OHLCV, adjustment policy, dividends and splits. | Backfill once, then ingest each trading day and replay corrections |
| Company fundamentals | Selected annual statements from SEC EDGAR, with period, filing date, accession number, units and revisions | Refresh on new filings and amendments |
| News and filings | Relevant events, publication timestamps and source links | Retrieve on demand or on publication, subject to data rights |
| Research records | Factor values, matured outcomes, alerts, briefings, proposals and experiment results | Append dated records and retain revisions |

Historical coverage, adjustment quality, API quotas and storage rights must be checked before scaling. Label fixed present-day cohorts as exploratory when historical membership is unavailable.

### Factor library and evaluation

Target **20–30 representative Alpha101 candidates**, with 24 as a planning estimate. Start with **#6, #12, #13, #33, #54 and #101**. Selection reflects data availability and diversity. Predictive value remains an empirical question.

- Cover momentum, reversals, price–volume relationships, volatility, liquidity and intraday range. Register each formula, explanation, version, inputs, lookback, missing-data policy and verification status.
- Test rolling operations within each ticker and cross-sectional ranks within each trading date. Protect input data from mutation. Label approximations explicitly. OHLC4 cannot substitute for true VWAP without changing the factor definition.
- Compute daily cross-sectional Spearman Rank IC between factor scores and forward returns over 1, 5 and 10 trading days. For close-derived signals, use the next eligible open as the entry reference and document exit timing. Leave immature outcomes pending.
- Track coverage, rolling IC, ICIR, decay, quantile spreads, turnover, correlations and sector stability. Show sample counts and flag insufficient history. Evaluate costs and slippage before reporting simulated strategy performance.
- Reserve chronological holdouts, separate overlapping label windows at split boundaries and record all variants tried. Compare results with simple baselines. Retain weak and retired factors in the research record.

Add revenue growth, gross and operating margins, ROE, current ratio, debt-to-equity, free cash flow margin and accruals as fundamental context. Use only disclosures available at the research timestamp. Flag missing or incomparable items and reconcile accounting totals before interpretation.

### Dashboard and alerts

Prototype in **Streamlit + Plotly**. Keep calculations in reusable Python services so **FastAPI + Next.js/React + TypeScript** can serve the final interface.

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

## Architecture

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
    N --> K
```

### Daily processing

1. Schedule after market close using the trading calendar. Record run ID, source timestamps and expected symbols. Retry transient errors and isolate failed symbols.
2. Save immutable inputs and quality reports in S3. Upsert validated rows into SQLite locally. Recompute affected windows when history changes. Recalculate cross-sectional ranks for affected dates.
3. Update signals, settle eligible forward returns and refresh evaluation metrics. A rerun must not duplicate rows, alerts or journal entries.
4. Run the daily assistant only after checking freshness and coverage. Mark incomplete runs and show missing inputs. Archive the briefing and proposals separately, including a reason when no new proposal is warranted.

Use **EventBridge Scheduler, Lambda and CloudWatch** for scheduled work within runtime and budget constraints. A cloud job must read durable cloud data independently of local SQLite. Evaluate partitioned Parquet and Athena for shared analytics as volume grows.

### Two agent workflows

- **Interactive research.** A LangGraph coordinator delegates to quantitative, financial and news tools through MCP. Python and SQL calculate results. The assistant cites data dates, formulas and source documents, and says when evidence is insufficient.
- **Daily research.** Review new signals, user interests, prior studies and rejected ideas. Save a dated summary of changes and a separate list of testable proposals. Each proposal includes rationale, inputs, horizon, baseline, validation plan and status.
- **Memory and verification.** Keep user-approved preferences separate from opinions, hypotheses and verified findings. Retrieve relevant prior work, preserve negative results and allow corrections. Use filing retrieval with section-level citations. Treat retrieved text as untrusted input.
- **Controls.** Allowlist tools, validate parameters, bound agent loops and log tool outcomes without secrets. Check numerical consistency, citation support and duplicate suggestions. Keep research records private.

## Roadmap

Dates are planning targets. Check boxes only after demonstrating the stated outcome.

### M1 · Research MVP · 2027-01-05

- [ ] Run one ticker through ingestion, SQLite and S3. Replay the snapshot and verify idempotency.
- [ ] Confirm a historical data source and build a pilot panel with documented gaps and adjustments.
- [ ] Verify six starter factors against small hand-calculated examples and compute initial Rank IC.
- [ ] Answer a real factor query through MCP and reconcile the response with SQL. Add a simple Streamlit view if time permits.

### M2 · Daily monitoring · 2027-01-17

- [ ] Automate daily updates, failure reporting, replay and incremental factor calculations.
- [ ] Expand toward 80–150 stocks and 20–30 tested candidates. Report unavailable inputs and limitations.
- [ ] Deliver interactive factor charts, horizon comparisons, data quality indicators and deduplicated alerts.

### M3 · Research assistant · 2027-01-25

- [ ] Connect financial facts, filings and relevant news to stock views and evidence-backed chat.
- [ ] Archive daily summaries and proposals. Retrieve prior research and distinguish hypotheses from verified results.
- [ ] Track experiments by dataset, universe, factor version, time split, parameters, outcome and limitations.

### M4 · Web product · Days 36–40

- [ ] Expose shared research services through FastAPI and connect the web dashboard, chat and journal.
- [ ] Verify repeatable setup, automated tests, deployment configuration and an end-to-end demonstration.

## Release checks

- [ ] **Data integrity.** A failed or repeated run is observable and recoverable. Replaying the same snapshot produces consistent results.
- [ ] **Research integrity.** A historical evaluation excludes future disclosures and immature labels. Results identify the universe, horizon, sample size and assumptions.
- [ ] **User workflow.** Follow an alert to a chart, ask a question, verify its sources and save a research proposal.
- [ ] **Daily archive.** Retrieve a prior briefing, proposal and outcome by date. An incomplete day cannot silently appear complete.

### Maintaining this README

Update the implementation table, milestone checkboxes, review date and runnable commands with each feature. Link the relevant test or example when closing an item. Move delayed work forward explicitly and keep experimental results separate from product claims.

**Later research** may include LightGBM, SHAP, walk-forward validation, automated experiments and paper trading. Live order execution is outside v1.0.

## References

- [Zura Kakushadze, 101 Formulaic Alphas](https://arxiv.org/abs/1601.00991)
- [SEC EDGAR data APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
- [Alpha Vantage documentation](https://www.alphavantage.co/documentation/)

FinResearch AI supports research and education. Signals flag questions for investigation. Historical performance does not establish future profitability.
