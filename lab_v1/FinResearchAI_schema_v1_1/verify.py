import sqlite3
from pathlib import Path
c=sqlite3.connect(':memory:')
e=c.execute
c.executescript(Path(__file__).with_name('schema.sql').read_text())
def reject(q):
    try:e(q)
    except sqlite3.IntegrityError:return
    raise AssertionError(q)
e("insert into companies(name) values('Example')")
e("insert into securities(company,currency) values(1,'USD')")
e("insert into universes values(1,'test','v1','fixed')")
e("insert into members values(1,1,1,'2020-01-01',NULL)")
reject("insert into members values(2,1,1,'2021-01-01',NULL)")
e("insert into datasets values(1,'tech','v1','demo',1,'2026-12-31','raw','XNYS',NULL)")
for i,status in enumerate(['complete','complete','failed'],1):
 e("insert into pipeline_runs(id,dataset,run_key,job,started_at,status,cutoff_at) values(?,1,?,'ETL','2026-01-10',?,'2026-01-10T23:00:00Z')",(i,str(i),status))
q="""insert into daily_prices(dataset,run,security,trade_date,open,high,low,close,volume,fetched_at)
values(1,?,1,'2026-01-09',10,12,8,?,100,'2026-01-10T01:00:00Z')
on conflict(dataset,security,trade_date) do update set run=excluded.run,close=excluded.close,fetched_at=excluded.fetched_at
where daily_prices.close IS NOT excluded.close"""
for args in [(1,11),(1,11),(2,12)]:e(q,args)
assert e('select count(*) from daily_prices').fetchone()==(1,)
assert e("select json_extract(prior_json,'$.close') from daily_price_revisions").fetchall()==[(11,)]
reject("update daily_prices set trade_date='2026-01-11'")
reject("insert into pipeline_watermarks values(1,1,3,1,'prices','2026-01-09')")
reject("insert into forward_returns values(1,1,1,1,'2026-01-05',1,'2026-01-06','2026-01-07',100,110,9,'2026-01-08')")
reject("insert into forward_returns values(1,1,1,1,'2026-01-05',1,'2026-01-06','2026-01-07',100,110,0.1,'2026-01-05')")
reject("insert into corporate_actions values(1,1,1,1,'bad','split','2026-01-08','2026-01-07',-2,1,'USD')")
c.commit()
try:
 with c:
    e(q,(3,9))
    e("insert into pipeline_watermarks values(1,1,3,1,'prices','2026-01-09')")
except sqlite3.IntegrityError:pass
assert e('select close from daily_prices').fetchone()==(12,)
assert e('select count(*) from daily_price_revisions').fetchone()==(1,)
assert not list(e('pragma foreign_key_check'))
print('PASS',e('pragma integrity_check').fetchone())
