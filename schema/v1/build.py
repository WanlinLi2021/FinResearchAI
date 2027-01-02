from pathlib import Path
spec="""
#Identity
companies name cik? sector? industry? country? website? :cik
securities company@companies share_class? currency listed_on? delisted_on?
listings security@securities exchange symbol valid_from valid_to? :exchange,symbol,valid_from
universes name version rules :name,version
members universe@universes security@securities valid_from valid_to? :universe,security,valid_from
#Lineage
datasets name version kind universe@universes cutoff_at adjustment_policy calendar manifest_uri? :name,version
pipeline_runs cutoff_at dataset@datasets run_key job started_at finished_at? status source_uri? error? :dataset,run_key
dataset_snapshots run@pipeline_runs manifest_uri sha256 published_at :run
pipeline_watermarks dataset@datasets run@pipeline_runs security@securities pipeline last_successful_date :dataset,security,pipeline
data_quality_issues run@pipeline_runs security@securities? affected_date? rule_code severity details resolution_status resolved_at?
#Market
trading_sessions calendar_code session_date open_at close_at is_early_close+ :calendar_code,session_date
daily_prices dataset@datasets run@pipeline_runs security@securities trade_date open~ high~ low~ close~ volume~ adj_open~? adj_high~? adj_low~? adj_close~? adj_volume~? fetched_at :dataset,security,trade_date
daily_price_revisions price@daily_prices old_run@pipeline_runs replacement_run@pipeline_runs recorded_at prior_json
corporate_actions dataset@datasets run@pipeline_runs security@securities event_key action_type effective_date available_at split_ratio~? dividend~? currency? :dataset,security,event_key
forward_returns dataset@datasets run@pipeline_runs security@securities signal_date horizon+ entry_date exit_date entry_price~ exit_price~ return_value~ available_at :dataset,security,signal_date,horizon
#Factors
factor_definitions code name family description :code
factor_versions factor@factor_definitions version formula inputs_json lookback+ status code_ref :factor,version
factor_values dataset@datasets run@pipeline_runs version@factor_versions security@securities signal_date score~ available_at :dataset,version,security,signal_date
factor_daily_evaluations dataset@datasets run@pipeline_runs version@factor_versions signal_date horizon+ ic~? spread~? pairs+ coverage~ :dataset,version,signal_date,horizon
factor_period_evaluations dataset@datasets run@pipeline_runs version@factor_versions start_date end_date horizon+ mean_ic~? icir~? turnover~? sample_days+ :dataset,version,start_date,end_date,horizon
factor_quantile_returns evaluation@factor_daily_evaluations bucket+ n_stocks+ mean_return~? :evaluation,bucket
factor_correlations dataset@datasets run@pipeline_runs left_version@factor_versions right_version@factor_versions start_date end_date method correlation~ :dataset,left_version,right_version,start_date,end_date,method
#Fundamentals
filings company@companies accession form period_end available_at url run@pipeline_runs :accession
financial_facts filing@filings taxonomy tag context_key period_start? period_end unit amount :filing,taxonomy,tag,context_key,unit
financial_ratios filing@filings prior_filing@filings? metric version value~? available_at :filing,metric,version
news url title published_at source run@pipeline_runs :url
news_companies article@news company@companies :article,company
alerts run@pipeline_runs security@securities? version@factor_versions? rule triggered_at dedup_key evidence_json :run,dedup_key
#Agents
conversations title created_at
messages conversation@conversations role body created_at
agent_runs run@pipeline_runs message@messages? agent model prompt_version started_at status
tool_calls agent_run@agent_runs tool arguments_json result_ref? called_at status
agent_evaluations agent_run@agent_runs criterion score~ notes? evaluated_at
#Research
daily_briefings agent_run@agent_runs day revision+ body evidence_json :agent_run,day,revision
research_proposals briefing@daily_briefings? agent_run@agent_runs hypothesis config_json status created_at
experiments snapshot@dataset_snapshots proposal@research_proposals run@pipeline_runs config_json code_ref status started_at
experiment_results experiment@experiments metric value~? details? :experiment,metric
verified_findings result@experiment_results conclusion verdict verified_at
agent_memories finding@verified_findings? message@messages? kind body approved+ created_at
"""
checks={'daily_prices':['low>0 AND low<=open AND open<=high AND low<=close AND close<=high AND volume>=0'],'forward_returns':['entry_date>signal_date AND exit_date>entry_date AND entry_price>0 AND exit_price>0'],'factor_daily_evaluations':['coverage BETWEEN 0 AND 1 AND pairs>=0 AND (ic IS NULL OR ic BETWEEN -1 AND 1)'],'factor_correlations':['left_version<right_version AND correlation BETWEEN -1 AND 1'],'agent_memories':['approved IN (0,1) AND (finding IS NOT NULL OR message IS NOT NULL)'],'datasets':["kind IN ('demo','local','production')"],'corporate_actions':['split_ratio IS NULL OR split_ratio>0','split_ratio IS NOT NULL OR dividend IS NOT NULL']}
checks['forward_returns']+=['date(available_at) IS NOT NULL AND date(available_at)>=exit_date','abs(return_value-(exit_price*1.0/entry_price-1))<0.00000001']
checks['trading_sessions']=['open_at<close_at AND is_early_close IN (0,1)']
checks['dataset_snapshots']=['length(sha256)=64']
sql=['PRAGMA foreign_keys=ON;','BEGIN;']
db=['// FinResearch AI | v1 | UTC timestamps and ISO dates stored as text. SQLite checks in schema.sql.']
groups={}
for line in spec.strip().splitlines():
 if line.startswith('#'):
    group=line[1:];groups[group]=[];continue
 t,*fields=line.split();groups[group].append(t)
 cols=['id INTEGER PRIMARY KEY'];db.append('Table '+t+' {\n  id integer [pk]')
 for f in fields:
    if f.startswith(':'):
        cols.append('UNIQUE ('+f[1:]+')')
        db.append('  indexes {\n    ('+f[1:]+') [unique]\n  }');continue
    k,_,ref=f.rstrip('?+~').partition('@')
    ty='integer' if ref or '+' in f else 'real' if '~' in f else 'text'
    attr=[] if '?' in f else ['not null']
    col=k+' '+ty.upper()+(' NOT NULL' if attr else '')
    if ref:col+=' REFERENCES '+ref+'(id)';attr.append('ref: > '+ref+'.id')
    cols.append(col)
    db.append('  '+k+' '+ty+(' ['+', '.join(attr)+']' if attr else ''))
    if k in ('horizon','lookback','revision','bucket'):cols.append('CHECK('+k+'>0)')
 guards=[x for x in cols if x.startswith('CHECK')]
 cols=[x for x in cols if x not in guards]+guards+['CHECK('+x+')' for x in checks.get(t,[])]
 if 'valid_to?' in fields:cols.append('CHECK(valid_to IS NULL OR valid_to>valid_from)')
 sql.append('CREATE TABLE '+t+' (\n  '+',\n  '.join(cols)+'\n);')
 db.append('}\n')
for g,names in groups.items():db.append('TableGroup '+g+' {\n  '+'\n  '.join(names)+'\n}\n')
sql+=['CREATE INDEX price_history ON daily_prices(security,trade_date);','CREATE INDEX factor_slice ON factor_values(run,version,signal_date);','CREATE INDEX disclosure_time ON filings(company,available_at);',]
sql.append(Path('rules.sql').read_text())
sql.extend(['PRAGMA user_version=11;', 'COMMIT;'])
Path('schema.sql').write_text('\n'.join(sql)+'\n')
Path('FinResearchAI.dbml').write_text('\n'.join(db)+'\n')
