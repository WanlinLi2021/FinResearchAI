"""Alpha101 research conventions. Matrices indexed by session, columns by symbol."""
import numpy as np
import pandas as pd

# First 10 form the development cohort. All 30 are the v1 pilot.
SYMBOLS = "AAPL MSFT NVDA AMD INTC QCOM TXN IBM ORCL ADBE AVGO MU AMAT LRCX KLAC ADI MCHP NXPI ON MPWR CRM NOW INTU CSCO ANET PANW FTNT CDNS SNPS ACN".split()
def rank(x):
    return x.rank(axis=1,pct=True,method="average")

def ts(x,n):
    return x.rolling(n).rank(pct=True)

def corr(x,y,n):
    r=x.rolling(n).corr(y)
    return r.where((x.rolling(n).max()>x.rolling(n).min()) &
                   (y.rolling(n).max()>y.rolling(n).min())).clip(-1,1)

def compute(p):
    o,h,l,c,v=[p[k] for k in "ohlcv"]
    r=c.pct_change(fill_method=None)
    a={}
    def add(i,days,name,formula,x):
        a[f"A{i:03}"]=(days,name,formula,x.replace([np.inf,-np.inf],np.nan))
    add(2,8,"量变与日内涨幅排名","-ρ(R(Δ₂ log V),R((C-O)/O),6)",-corr(rank(np.log(v).diff(2)),rank((c-o)/o),6))
    add(3,10,"开盘与量排名","-ρ(R(O),R(V),10)",-corr(rank(o),rank(v),10))
    add(4,9,"低价排名的历史位置","-T(R(L),9)",-ts(rank(l),9))
    add(6,10,"开盘与成交量","-ρ(O,V,10)",-corr(o,v,10))
    add(12,2,"量变方向与价差","-sign(Δ₁ V) × Δ₁ C",-np.sign(v.diff())*c.diff())
    for i,x,k in [(13,c,"C"),(16,h,"H")]:
        add(i,5,k+" 与量排名协方差",f"-R(cov(R({k}),R(V),5))",-rank(rank(x).rolling(5).cov(rank(v))))
    add(14,10,"收益变化与量价","-R(Δ₃ r) × ρ(O,V,10)",-rank(r.diff(3))*corr(o,v,10))
    add(15,5,"短期量价相关累积","-sum(R(ρ(R(H),R(V),3)),3)",-rank(corr(rank(h),rank(v),3)).rolling(3).sum())
    add(20,2,"开盘相对昨日区间","-R(O-H₋₁) R(O-C₋₁) R(O-L₋₁)",-rank(o-h.shift())*rank(o-c.shift())*rank(o-l.shift()))
    add(22,20,"相关性变化与波动","-Δ₅ ρ(H,V,5) × R(sd(C,20))",-corr(h,v,5).diff(5)*rank(c.rolling(20).std()))
    m=h.rolling(20).mean()
    add(23,20,"高于均线的高价变化","H>mean(H,20) ? -Δ₂ H : 0",(-h.diff(2)).where(h>m,0).where(m.notna()))
    add(26,11,"量与高价排名相关峰值","-max(ρ(T(V,5),T(H,5),5),3)",-corr(ts(v,5),ts(h,5),5).rolling(3).max())
    add(33,1,"开收比排名","R(O/C-1)",rank(o/c-1))
    add(38,10,"收盘历史位置与日内变化","-R(T(C,10)) × R(C/O)",-rank(ts(c,10))*rank(c/o))
    add(40,10,"高价波动与量价关系","-R(sd(H,10)) × ρ(H,V,10)",-rank(h.rolling(10).std())*corr(h,v,10))
    add(44,5,"最高价与相对成交量","-ρ(H,R(V),5)",-corr(h,rank(v),5))
    add(53,10,"收盘位置变化","-Δ₉ ((2C-L-H)/(C-L))",-((2*c-l-h)/(c-l).replace(0,np.nan)).diff(9))
    add(54,1,"日内位置与开收比","-((L-C)/(L-H)) × (O/C)⁵",-(l-c)/(l-h).replace(0,np.nan)*(o/c)**5)
    add(101,1,"日内实体占振幅","(C-O)/(H-L+0.001)",(c-o)/(h-l+0.001))
    return dict(sorted(a.items()))

def evaluate(x,o,n):
    # Observation at close t, entry next open, exit n sessions later.
    y=o.shift(-1-n)/o.shift(-1)-1
    z=x.where(y.notna())
    y=y.where(z.notna())
    count=z.count(axis=1)
    u,w=rank(z),rank(y)
    du=u.sub(u.mean(axis=1),axis=0)
    dw=w.sub(w.mean(axis=1),axis=0)
    den=((du**2).sum(axis=1)*(dw**2).sum(axis=1))**0.5
    ic=(du*dw).sum(axis=1)/den.replace(0,np.nan)
    spread=y.where(u>.8).mean(axis=1)-y.where(u<=.2).mean(axis=1)
    return pd.DataFrame({'IC':ic.where(count>=10),'Spread':spread.where(count>=10),
                         'Pairs':count,'Coverage':x.notna().mean(axis=1)})
