import argparse, sqlite3
from pathlib import Path
import pandas as pd
import numpy as np
from factors import SYMBOLS, compute, evaluate

ROOT=Path(__file__).resolve().parent
def load(path=''):
    if path:
        with sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True) as db:
            data=pd.read_sql('SELECT symbol, trade_date, open, high, low, close, volume FROM daily_prices',db)
        data=data[data.symbol.isin(SYMBOLS)]
        if data.empty:
            raise ValueError("股票池无记录。请先导入 AAPL 等样本或切回 DEMO。")
        p={k[0]:data.pivot(index='trade_date',columns='symbol',values=k).sort_index().astype(float)
           for k in ['open','high','low','close','volume']}
        for x in p.values():
            x.index=pd.to_datetime(x.index)
        return p
    rng=np.random.default_rng(42)
    def noise():
        return pd.DataFrame(rng.normal(size=(180,30)),index=pd.bdate_range(end='2026-12-28',periods=180),columns=SYMBOLS)
    c=100*np.exp((noise()*.018).cumsum())
    o=c*np.exp(noise()*.01)
    return dict(o=o,h=np.maximum(o,c)*1.01,l=np.minimum(o,c)*.99,c=c,v=np.exp(14+noise()*.5).round())

def refresh(path='',out='research.db'):
    if path and Path(path).resolve()==Path(out).resolve():
        raise ValueError('输入输出库必须分开')
    p=load(path)
    ds='local' if path else 'demo'
    version='v1'
    date=p['c'].index[-1].date().isoformat()
    with sqlite3.connect(out) as db:
        db.executescript((ROOT/'schema.sql').read_text())
        db.execute("BEGIN")
        for table in ('scores','evaluation'):
            db.execute(f"DELETE FROM {table} WHERE dataset=? AND version=?",(ds,version))
        for key,(days,name,formula,x) in compute(p).items():
            db.execute('INSERT OR IGNORE INTO definitions VALUES (?,?,?,?,?)',(version,key,name,formula,days))
            db.executemany('INSERT INTO scores VALUES (?,?,?,?,?,?)',
              ((ds,version,key,str(t.date()),s,float(val)) for (t,s),val in x.stack().items() if pd.notna(val)))
            for n in [1,5,10]:
                ev=evaluate(x,p['o'],n)
                db.executemany('INSERT INTO evaluation VALUES (?,?,?,?,?,?,?,?,?)',
                  ((ds,version,key,str(t.date()),n,i,b,k,f) for t,i,b,k,f in ev.itertuples()))
        db.execute('INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?)',(ds,version+'-'+date,date,'computed',str(path or 'seed42')))
        print(ds, date, db.execute('SELECT count(*) FROM scores WHERE dataset=?',(ds,)).fetchone())
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--market')
    cli.add_argument('--out',default='research.db')
    args=cli.parse_args()
    refresh(args.market,args.out)
