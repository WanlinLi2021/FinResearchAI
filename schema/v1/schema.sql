PRAGMA foreign_keys=ON;
BEGIN;
CREATE TABLE companies (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  cik TEXT,
  sector TEXT,
  industry TEXT,
  country TEXT,
  website TEXT,
  UNIQUE (cik)
);
CREATE TABLE securities (
  id INTEGER PRIMARY KEY,
  company INTEGER NOT NULL REFERENCES companies(id),
  share_class TEXT,
  currency TEXT NOT NULL,
  listed_on TEXT,
  delisted_on TEXT
);
CREATE TABLE listings (
  id INTEGER PRIMARY KEY,
  security INTEGER NOT NULL REFERENCES securities(id),
  exchange TEXT NOT NULL,
  symbol TEXT NOT NULL,
  valid_from TEXT NOT NULL,
  valid_to TEXT,
  UNIQUE (exchange,symbol,valid_from),
  CHECK(valid_to IS NULL OR valid_to>valid_from)
);
CREATE TABLE universes (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  version TEXT NOT NULL,
  rules TEXT NOT NULL,
  UNIQUE (name,version)
);
CREATE TABLE members (
  id INTEGER PRIMARY KEY,
  universe INTEGER NOT NULL REFERENCES universes(id),
  security INTEGER NOT NULL REFERENCES securities(id),
  valid_from TEXT NOT NULL,
  valid_to TEXT,
  UNIQUE (universe,security,valid_from),
  CHECK(valid_to IS NULL OR valid_to>valid_from)
);
CREATE TABLE datasets (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  version TEXT NOT NULL,
  kind TEXT NOT NULL,
  universe INTEGER NOT NULL REFERENCES universes(id),
  cutoff_at TEXT NOT NULL,
  adjustment_policy TEXT NOT NULL,
  calendar TEXT NOT NULL,
  manifest_uri TEXT,
  UNIQUE (name,version),
  CHECK(kind IN ('demo','local','production'))
);
CREATE TABLE pipeline_runs (
  id INTEGER PRIMARY KEY,
  cutoff_at TEXT NOT NULL,
  dataset INTEGER NOT NULL REFERENCES datasets(id),
  run_key TEXT NOT NULL,
  job TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL,
  source_uri TEXT,
  error TEXT,
  UNIQUE (dataset,run_key)
);
CREATE TABLE dataset_snapshots (
  id INTEGER PRIMARY KEY,
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  manifest_uri TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  published_at TEXT NOT NULL,
  UNIQUE (run),
  CHECK(length(sha256)=64)
);
CREATE TABLE pipeline_watermarks (
  id INTEGER PRIMARY KEY,
  dataset INTEGER NOT NULL REFERENCES datasets(id),
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  security INTEGER NOT NULL REFERENCES securities(id),
  pipeline TEXT NOT NULL,
  last_successful_date TEXT NOT NULL,
  UNIQUE (dataset,security,pipeline)
);
CREATE TABLE data_quality_issues (
  id INTEGER PRIMARY KEY,
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  security INTEGER REFERENCES securities(id),
  affected_date TEXT,
  rule_code TEXT NOT NULL,
  severity TEXT NOT NULL,
  details TEXT NOT NULL,
  resolution_status TEXT NOT NULL,
  resolved_at TEXT
);
CREATE TABLE trading_sessions (
  id INTEGER PRIMARY KEY,
  calendar_code TEXT NOT NULL,
  session_date TEXT NOT NULL,
  open_at TEXT NOT NULL,
  close_at TEXT NOT NULL,
  is_early_close INTEGER NOT NULL,
  UNIQUE (calendar_code,session_date),
  CHECK(open_at<close_at AND is_early_close IN (0,1))
);
CREATE TABLE daily_prices (
  id INTEGER PRIMARY KEY,
  dataset INTEGER NOT NULL REFERENCES datasets(id),
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  security INTEGER NOT NULL REFERENCES securities(id),
  trade_date TEXT NOT NULL,
  open REAL NOT NULL,
  high REAL NOT NULL,
  low REAL NOT NULL,
  close REAL NOT NULL,
  volume REAL NOT NULL,
  adj_open REAL,
  adj_high REAL,
  adj_low REAL,
  adj_close REAL,
  adj_volume REAL,
  fetched_at TEXT NOT NULL,
  UNIQUE (dataset,security,trade_date),
  CHECK(low>0 AND low<=open AND open<=high AND low<=close AND close<=high AND volume>=0)
);
CREATE TABLE daily_price_revisions (
  id INTEGER PRIMARY KEY,
  price INTEGER NOT NULL REFERENCES daily_prices(id),
  old_run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  replacement_run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  recorded_at TEXT NOT NULL,
  prior_json TEXT NOT NULL
);
CREATE TABLE corporate_actions (
  id INTEGER PRIMARY KEY,
  dataset INTEGER NOT NULL REFERENCES datasets(id),
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  security INTEGER NOT NULL REFERENCES securities(id),
  event_key TEXT NOT NULL,
  action_type TEXT NOT NULL,
  effective_date TEXT NOT NULL,
  available_at TEXT NOT NULL,
  split_ratio REAL,
  dividend REAL,
  currency TEXT,
  UNIQUE (dataset,security,event_key),
  CHECK(split_ratio IS NULL OR split_ratio>0),
  CHECK(split_ratio IS NOT NULL OR dividend IS NOT NULL)
);
CREATE TABLE forward_returns (
  id INTEGER PRIMARY KEY,
  dataset INTEGER NOT NULL REFERENCES datasets(id),
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  security INTEGER NOT NULL REFERENCES securities(id),
  signal_date TEXT NOT NULL,
  horizon INTEGER NOT NULL,
  entry_date TEXT NOT NULL,
  exit_date TEXT NOT NULL,
  entry_price REAL NOT NULL,
  exit_price REAL NOT NULL,
  return_value REAL NOT NULL,
  available_at TEXT NOT NULL,
  UNIQUE (dataset,security,signal_date,horizon),
  CHECK(horizon>0),
  CHECK(entry_date>signal_date AND exit_date>entry_date AND entry_price>0 AND exit_price>0),
  CHECK(date(available_at) IS NOT NULL AND date(available_at)>=exit_date),
  CHECK(abs(return_value-(exit_price*1.0/entry_price-1))<0.00000001)
);
CREATE TABLE factor_definitions (
  id INTEGER PRIMARY KEY,
  code TEXT NOT NULL,
  name TEXT NOT NULL,
  family TEXT NOT NULL,
  description TEXT NOT NULL,
  UNIQUE (code)
);
CREATE TABLE factor_versions (
  id INTEGER PRIMARY KEY,
  factor INTEGER NOT NULL REFERENCES factor_definitions(id),
  version TEXT NOT NULL,
  formula TEXT NOT NULL,
  inputs_json TEXT NOT NULL,
  lookback INTEGER NOT NULL,
  status TEXT NOT NULL,
  code_ref TEXT NOT NULL,
  UNIQUE (factor,version),
  CHECK(lookback>0)
);
CREATE TABLE factor_values (
  id INTEGER PRIMARY KEY,
  dataset INTEGER NOT NULL REFERENCES datasets(id),
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  version INTEGER NOT NULL REFERENCES factor_versions(id),
  security INTEGER NOT NULL REFERENCES securities(id),
  signal_date TEXT NOT NULL,
  score REAL NOT NULL,
  available_at TEXT NOT NULL,
  UNIQUE (dataset,version,security,signal_date)
);
CREATE TABLE factor_daily_evaluations (
  id INTEGER PRIMARY KEY,
  dataset INTEGER NOT NULL REFERENCES datasets(id),
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  version INTEGER NOT NULL REFERENCES factor_versions(id),
  signal_date TEXT NOT NULL,
  horizon INTEGER NOT NULL,
  ic REAL,
  spread REAL,
  pairs INTEGER NOT NULL,
  coverage REAL NOT NULL,
  UNIQUE (dataset,version,signal_date,horizon),
  CHECK(horizon>0),
  CHECK(coverage BETWEEN 0 AND 1 AND pairs>=0 AND (ic IS NULL OR ic BETWEEN -1 AND 1))
);
CREATE TABLE factor_period_evaluations (
  id INTEGER PRIMARY KEY,
  dataset INTEGER NOT NULL REFERENCES datasets(id),
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  version INTEGER NOT NULL REFERENCES factor_versions(id),
  start_date TEXT NOT NULL,
  end_date TEXT NOT NULL,
  horizon INTEGER NOT NULL,
  mean_ic REAL,
  icir REAL,
  turnover REAL,
  sample_days INTEGER NOT NULL,
  UNIQUE (dataset,version,start_date,end_date,horizon),
  CHECK(horizon>0)
);
CREATE TABLE factor_quantile_returns (
  id INTEGER PRIMARY KEY,
  evaluation INTEGER NOT NULL REFERENCES factor_daily_evaluations(id),
  bucket INTEGER NOT NULL,
  n_stocks INTEGER NOT NULL,
  mean_return REAL,
  UNIQUE (evaluation,bucket),
  CHECK(bucket>0)
);
CREATE TABLE factor_correlations (
  id INTEGER PRIMARY KEY,
  dataset INTEGER NOT NULL REFERENCES datasets(id),
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  left_version INTEGER NOT NULL REFERENCES factor_versions(id),
  right_version INTEGER NOT NULL REFERENCES factor_versions(id),
  start_date TEXT NOT NULL,
  end_date TEXT NOT NULL,
  method TEXT NOT NULL,
  correlation REAL NOT NULL,
  UNIQUE (dataset,left_version,right_version,start_date,end_date,method),
  CHECK(left_version<right_version AND correlation BETWEEN -1 AND 1)
);
CREATE TABLE filings (
  id INTEGER PRIMARY KEY,
  company INTEGER NOT NULL REFERENCES companies(id),
  accession TEXT NOT NULL,
  form TEXT NOT NULL,
  period_end TEXT NOT NULL,
  available_at TEXT NOT NULL,
  url TEXT NOT NULL,
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  UNIQUE (accession)
);
CREATE TABLE financial_facts (
  id INTEGER PRIMARY KEY,
  filing INTEGER NOT NULL REFERENCES filings(id),
  taxonomy TEXT NOT NULL,
  tag TEXT NOT NULL,
  context_key TEXT NOT NULL,
  period_start TEXT,
  period_end TEXT NOT NULL,
  unit TEXT NOT NULL,
  amount TEXT NOT NULL,
  UNIQUE (filing,taxonomy,tag,context_key,unit)
);
CREATE TABLE financial_ratios (
  id INTEGER PRIMARY KEY,
  filing INTEGER NOT NULL REFERENCES filings(id),
  prior_filing INTEGER REFERENCES filings(id),
  metric TEXT NOT NULL,
  version TEXT NOT NULL,
  value REAL,
  available_at TEXT NOT NULL,
  UNIQUE (filing,metric,version)
);
CREATE TABLE news (
  id INTEGER PRIMARY KEY,
  url TEXT NOT NULL,
  title TEXT NOT NULL,
  published_at TEXT NOT NULL,
  source TEXT NOT NULL,
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  UNIQUE (url)
);
CREATE TABLE news_companies (
  id INTEGER PRIMARY KEY,
  article INTEGER NOT NULL REFERENCES news(id),
  company INTEGER NOT NULL REFERENCES companies(id),
  UNIQUE (article,company)
);
CREATE TABLE alerts (
  id INTEGER PRIMARY KEY,
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  security INTEGER REFERENCES securities(id),
  version INTEGER REFERENCES factor_versions(id),
  rule TEXT NOT NULL,
  triggered_at TEXT NOT NULL,
  dedup_key TEXT NOT NULL,
  evidence_json TEXT NOT NULL,
  UNIQUE (run,dedup_key)
);
CREATE TABLE conversations (
  id INTEGER PRIMARY KEY,
  title TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE messages (
  id INTEGER PRIMARY KEY,
  conversation INTEGER NOT NULL REFERENCES conversations(id),
  role TEXT NOT NULL,
  body TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE agent_runs (
  id INTEGER PRIMARY KEY,
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  message INTEGER REFERENCES messages(id),
  agent TEXT NOT NULL,
  model TEXT NOT NULL,
  prompt_version TEXT NOT NULL,
  started_at TEXT NOT NULL,
  status TEXT NOT NULL
);
CREATE TABLE tool_calls (
  id INTEGER PRIMARY KEY,
  agent_run INTEGER NOT NULL REFERENCES agent_runs(id),
  tool TEXT NOT NULL,
  arguments_json TEXT NOT NULL,
  result_ref TEXT,
  called_at TEXT NOT NULL,
  status TEXT NOT NULL
);
CREATE TABLE agent_evaluations (
  id INTEGER PRIMARY KEY,
  agent_run INTEGER NOT NULL REFERENCES agent_runs(id),
  criterion TEXT NOT NULL,
  score REAL NOT NULL,
  notes TEXT,
  evaluated_at TEXT NOT NULL
);
CREATE TABLE daily_briefings (
  id INTEGER PRIMARY KEY,
  agent_run INTEGER NOT NULL REFERENCES agent_runs(id),
  day TEXT NOT NULL,
  revision INTEGER NOT NULL,
  body TEXT NOT NULL,
  evidence_json TEXT NOT NULL,
  UNIQUE (agent_run,day,revision),
  CHECK(revision>0)
);
CREATE TABLE research_proposals (
  id INTEGER PRIMARY KEY,
  briefing INTEGER REFERENCES daily_briefings(id),
  agent_run INTEGER NOT NULL REFERENCES agent_runs(id),
  hypothesis TEXT NOT NULL,
  config_json TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE experiments (
  id INTEGER PRIMARY KEY,
  snapshot INTEGER NOT NULL REFERENCES dataset_snapshots(id),
  proposal INTEGER NOT NULL REFERENCES research_proposals(id),
  run INTEGER NOT NULL REFERENCES pipeline_runs(id),
  config_json TEXT NOT NULL,
  code_ref TEXT NOT NULL,
  status TEXT NOT NULL,
  started_at TEXT NOT NULL
);
CREATE TABLE experiment_results (
  id INTEGER PRIMARY KEY,
  experiment INTEGER NOT NULL REFERENCES experiments(id),
  metric TEXT NOT NULL,
  value REAL,
  details TEXT,
  UNIQUE (experiment,metric)
);
CREATE TABLE verified_findings (
  id INTEGER PRIMARY KEY,
  result INTEGER NOT NULL REFERENCES experiment_results(id),
  conclusion TEXT NOT NULL,
  verdict TEXT NOT NULL,
  verified_at TEXT NOT NULL
);
CREATE TABLE agent_memories (
  id INTEGER PRIMARY KEY,
  finding INTEGER REFERENCES verified_findings(id),
  message INTEGER REFERENCES messages(id),
  kind TEXT NOT NULL,
  body TEXT NOT NULL,
  approved INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  CHECK(approved IN (0,1) AND (finding IS NOT NULL OR message IS NOT NULL))
);
CREATE INDEX price_history ON daily_prices(security,trade_date);
CREATE INDEX factor_slice ON factor_values(run,version,signal_date);
CREATE INDEX disclosure_time ON filings(company,available_at);
CREATE TRIGGER members_overlap_INSERT BEFORE INSERT ON members WHEN EXISTS(SELECT 1 FROM members WHERE universe=NEW.universe AND security=NEW.security AND id IS NOT NEW.id AND valid_from<coalesce(NEW.valid_to,'9999-12-31') AND NEW.valid_from<coalesce(valid_to,'9999-12-31')) BEGIN SELECT RAISE(ABORT,'overlap'); END;
CREATE TRIGGER members_overlap_UPDATE BEFORE UPDATE ON members WHEN EXISTS(SELECT 1 FROM members WHERE universe=NEW.universe AND security=NEW.security AND id IS NOT NEW.id AND valid_from<coalesce(NEW.valid_to,'9999-12-31') AND NEW.valid_from<coalesce(valid_to,'9999-12-31')) BEGIN SELECT RAISE(ABORT,'overlap'); END;
CREATE TRIGGER listings_overlap_INSERT BEFORE INSERT ON listings WHEN EXISTS(SELECT 1 FROM listings WHERE exchange=NEW.exchange AND symbol=NEW.symbol AND id IS NOT NEW.id AND valid_from<coalesce(NEW.valid_to,'9999-12-31') AND NEW.valid_from<coalesce(valid_to,'9999-12-31')) BEGIN SELECT RAISE(ABORT,'overlap'); END;
CREATE TRIGGER listings_overlap_UPDATE BEFORE UPDATE ON listings WHEN EXISTS(SELECT 1 FROM listings WHERE exchange=NEW.exchange AND symbol=NEW.symbol AND id IS NOT NEW.id AND valid_from<coalesce(NEW.valid_to,'9999-12-31') AND NEW.valid_from<coalesce(valid_to,'9999-12-31')) BEGIN SELECT RAISE(ABORT,'overlap'); END;
CREATE TRIGGER pipeline_runs_dataset_cutoff_INSERT BEFORE INSERT ON pipeline_runs WHEN NOT EXISTS(SELECT 1 FROM datasets WHERE id=NEW.dataset AND datetime(NEW.cutoff_at)<=datetime(cutoff_at)) BEGIN SELECT RAISE(ABORT,'dataset_cutoff'); END;
CREATE TRIGGER pipeline_runs_dataset_cutoff_UPDATE BEFORE UPDATE ON pipeline_runs WHEN NOT EXISTS(SELECT 1 FROM datasets WHERE id=NEW.dataset AND datetime(NEW.cutoff_at)<=datetime(cutoff_at)) BEGIN SELECT RAISE(ABORT,'dataset_cutoff'); END;
CREATE TRIGGER daily_prices_invalid_run_INSERT BEFORE INSERT ON daily_prices WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.trade_date)<=date(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER daily_prices_invalid_run_UPDATE BEFORE UPDATE ON daily_prices WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.trade_date)<=date(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER factor_values_invalid_run_INSERT BEFORE INSERT ON factor_values WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.signal_date)<=date(cutoff_at) AND datetime(NEW.available_at)<=datetime(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER factor_values_invalid_run_UPDATE BEFORE UPDATE ON factor_values WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.signal_date)<=date(cutoff_at) AND datetime(NEW.available_at)<=datetime(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER corporate_actions_invalid_run_INSERT BEFORE INSERT ON corporate_actions WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.effective_date)<=date(cutoff_at) AND datetime(NEW.available_at)<=datetime(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER corporate_actions_invalid_run_UPDATE BEFORE UPDATE ON corporate_actions WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.effective_date)<=date(cutoff_at) AND datetime(NEW.available_at)<=datetime(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER forward_returns_invalid_run_INSERT BEFORE INSERT ON forward_returns WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.exit_date)<=date(cutoff_at) AND datetime(NEW.available_at)<=datetime(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER forward_returns_invalid_run_UPDATE BEFORE UPDATE ON forward_returns WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.exit_date)<=date(cutoff_at) AND datetime(NEW.available_at)<=datetime(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER factor_daily_evaluations_invalid_run_INSERT BEFORE INSERT ON factor_daily_evaluations WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.signal_date)<=date(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER factor_daily_evaluations_invalid_run_UPDATE BEFORE UPDATE ON factor_daily_evaluations WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.signal_date)<=date(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER factor_period_evaluations_invalid_run_INSERT BEFORE INSERT ON factor_period_evaluations WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.end_date)<=date(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER factor_period_evaluations_invalid_run_UPDATE BEFORE UPDATE ON factor_period_evaluations WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.end_date)<=date(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER factor_correlations_invalid_run_INSERT BEFORE INSERT ON factor_correlations WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.end_date)<=date(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER factor_correlations_invalid_run_UPDATE BEFORE UPDATE ON factor_correlations WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.end_date)<=date(cutoff_at)) BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER pipeline_watermarks_invalid_run_INSERT BEFORE INSERT ON pipeline_watermarks WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.last_successful_date)<=date(cutoff_at) AND status='complete') BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER pipeline_watermarks_invalid_run_UPDATE BEFORE UPDATE ON pipeline_watermarks WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.last_successful_date)<=date(cutoff_at) AND status='complete') BEGIN SELECT RAISE(ABORT,'invalid_run'); END;
CREATE TRIGGER dataset_snapshots_not_complete_INSERT BEFORE INSERT ON dataset_snapshots WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND status='complete') BEGIN SELECT RAISE(ABORT,'not_complete'); END;
CREATE TRIGGER dataset_snapshots_not_complete_UPDATE BEFORE UPDATE ON dataset_snapshots WHEN NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND status='complete') BEGIN SELECT RAISE(ABORT,'not_complete'); END;
CREATE TRIGGER experiments_wrong_snapshot_INSERT BEFORE INSERT ON experiments WHEN NOT EXISTS(SELECT 1 FROM dataset_snapshots s JOIN pipeline_runs p ON p.id=s.run JOIN pipeline_runs r ON r.id=NEW.run WHERE s.id=NEW.snapshot AND p.dataset=r.dataset) BEGIN SELECT RAISE(ABORT,'wrong_snapshot'); END;
CREATE TRIGGER experiments_wrong_snapshot_UPDATE BEFORE UPDATE ON experiments WHEN NOT EXISTS(SELECT 1 FROM dataset_snapshots s JOIN pipeline_runs p ON p.id=s.run JOIN pipeline_runs r ON r.id=NEW.run WHERE s.id=NEW.snapshot AND p.dataset=r.dataset) BEGIN SELECT RAISE(ABORT,'wrong_snapshot'); END;
CREATE TRIGGER immutable_key BEFORE UPDATE ON daily_prices WHEN OLD.dataset!=NEW.dataset OR OLD.security!=NEW.security OR OLD.trade_date!=NEW.trade_date OR OLD.id!=NEW.id BEGIN SELECT RAISE(ABORT,'immutable key'); END;
CREATE TRIGGER watermark_guard BEFORE UPDATE ON pipeline_watermarks WHEN NEW.last_successful_date<OLD.last_successful_date BEGIN SELECT RAISE(ABORT,'watermark regression'); END;
CREATE TRIGGER price_history_log AFTER UPDATE ON daily_prices WHEN OLD.open IS NOT NEW.open OR OLD.high IS NOT NEW.high OR OLD.low IS NOT NEW.low OR OLD.close IS NOT NEW.close OR OLD.volume IS NOT NEW.volume OR OLD.adj_open IS NOT NEW.adj_open OR OLD.adj_high IS NOT NEW.adj_high OR OLD.adj_low IS NOT NEW.adj_low OR OLD.adj_close IS NOT NEW.adj_close OR OLD.adj_volume IS NOT NEW.adj_volume
BEGIN
SELECT CASE WHEN NEW.run=OLD.run OR datetime(NEW.fetched_at)<datetime(OLD.fetched_at) THEN RAISE(ABORT,'stale or reused run') END;
INSERT INTO daily_price_revisions(price,old_run,replacement_run,recorded_at,prior_json)
VALUES(NEW.id,OLD.run,NEW.run,CURRENT_TIMESTAMP,json_object('open',OLD.open,'high',OLD.high,'low',OLD.low,'close',OLD.close,'volume',OLD.volume,'adj_open',OLD.adj_open,'adj_high',OLD.adj_high,'adj_low',OLD.adj_low,'adj_close',OLD.adj_close,'adj_volume',OLD.adj_volume,'fetched_at',OLD.fetched_at));
END;
CREATE TRIGGER lock_dataset_snapshots_UPDATE BEFORE UPDATE ON dataset_snapshots BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER lock_dataset_snapshots_DELETE BEFORE DELETE ON dataset_snapshots BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER lock_daily_price_revisions_UPDATE BEFORE UPDATE ON daily_price_revisions BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER lock_daily_price_revisions_DELETE BEFORE DELETE ON daily_price_revisions BEGIN SELECT RAISE(ABORT,'immutable'); END;
PRAGMA user_version=11;
COMMIT;
