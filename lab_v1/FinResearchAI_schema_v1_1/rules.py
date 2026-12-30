from pathlib import Path
q=[]
def check(t,test,why):
 for op in ('INSERT','UPDATE'):
    q.append(f"CREATE TRIGGER {t}_{why}_{op} BEFORE {op} ON {t} WHEN {test} BEGIN SELECT RAISE(ABORT,'{why}'); END;")
for t,key in [('members','universe=NEW.universe AND security=NEW.security'),('listings','exchange=NEW.exchange AND symbol=NEW.symbol')]:
 check(t,f"EXISTS(SELECT 1 FROM {t} WHERE {key} AND id IS NOT NEW.id AND valid_from<coalesce(NEW.valid_to,'9999-12-31') AND NEW.valid_from<coalesce(valid_to,'9999-12-31'))",'overlap')
check('pipeline_runs','NOT EXISTS(SELECT 1 FROM datasets WHERE id=NEW.dataset AND datetime(NEW.cutoff_at)<=datetime(cutoff_at))','dataset_cutoff')
for t,col in dict(daily_prices='trade_date',factor_values='signal_date',corporate_actions='effective_date',forward_returns='exit_date',factor_daily_evaluations='signal_date',factor_period_evaluations='end_date',factor_correlations='end_date',pipeline_watermarks='last_successful_date').items():
 extra=" AND status='complete'" if t=='pipeline_watermarks' else ''
 if t in ('factor_values','forward_returns','corporate_actions'):extra+=' AND datetime(NEW.available_at)<=datetime(cutoff_at)'
 check(t,f"NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND dataset=NEW.dataset AND date(NEW.{col})<=date(cutoff_at){extra})",'invalid_run')
check('dataset_snapshots',"NOT EXISTS(SELECT 1 FROM pipeline_runs WHERE id=NEW.run AND status='complete')",'not_complete')
check('experiments',"NOT EXISTS(SELECT 1 FROM dataset_snapshots s JOIN pipeline_runs p ON p.id=s.run JOIN pipeline_runs r ON r.id=NEW.run WHERE s.id=NEW.snapshot AND p.dataset=r.dataset)",'wrong_snapshot')
q.append("""CREATE TRIGGER immutable_key BEFORE UPDATE ON daily_prices WHEN OLD.dataset!=NEW.dataset OR OLD.security!=NEW.security OR OLD.trade_date!=NEW.trade_date OR OLD.id!=NEW.id BEGIN SELECT RAISE(ABORT,'immutable key'); END;
CREATE TRIGGER watermark_guard BEFORE UPDATE ON pipeline_watermarks WHEN NEW.last_successful_date<OLD.last_successful_date BEGIN SELECT RAISE(ABORT,'watermark regression'); END;""")
fields='open high low close volume adj_open adj_high adj_low adj_close adj_volume'.split()
diff=' OR '.join(f'OLD.{x} IS NOT NEW.{x}' for x in fields)
args=','.join(f"'{x}',OLD.{x}" for x in fields+['fetched_at'])
q.append(f"""CREATE TRIGGER price_history_log AFTER UPDATE ON daily_prices WHEN {diff}
BEGIN
SELECT CASE WHEN NEW.run=OLD.run OR datetime(NEW.fetched_at)<datetime(OLD.fetched_at) THEN RAISE(ABORT,'stale or reused run') END;
INSERT INTO daily_price_revisions(price,old_run,replacement_run,recorded_at,prior_json)
VALUES(NEW.id,OLD.run,NEW.run,CURRENT_TIMESTAMP,json_object({args}));
END;""")
for t in ('dataset_snapshots','daily_price_revisions'):
 for op in ('UPDATE','DELETE'):
    q.append(f"CREATE TRIGGER lock_{t}_{op} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT,'immutable'); END;")
Path('rules.sql').write_text('\n'.join(q))
