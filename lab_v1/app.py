from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import streamlit as st
import pandas as pd
from factors import compute, evaluate, rank
from finance import TAGS,METRICS,metrics
from run import load
st.set_page_config(page_title="FinResearch AI",layout="wide")
pages=['市场总览','个股研究','因子图书馆','因子评价','信号监控','研究助手','研究日志']
st.sidebar.title('FinResearch AI')
page=st.sidebar.radio('研究工作台',pages)
local=st.sidebar.checkbox("加载本地行情")
path=st.sidebar.text_input('SQLite 路径','data/market/market.db') if local else ''
@st.cache_data
def prepare(path,stamp):
    p=load(path)
    return p,compute(p)
try:
    p,a=prepare(path,Path(path).stat().st_mtime_ns if local else 0)
except Exception as e:
    st.error(str(e))
    st.stop()
c=p['c']
key=st.sidebar.selectbox('Alpha',list(a),index=3)
s=st.sidebar.selectbox('Ticker',c.columns)
n=st.sidebar.selectbox('持有交易日',[1,5,10],index=1)
days,name,formula,x=a[key]
ev=evaluate(x,p['o'],n)
st.title(page)
st.warning('本地行情 · 未验证复权、交易日与覆盖率，仅供调试' if local else 'DEMO · 30 只股票的模拟行情，日期为工作日，非真实市场结果')
st.caption(f"{c.index[-1].date()}   /   {key} · {name}   /   {s}   /   {n}D")
last=x.iloc[-1].dropna().sort_values(ascending=False)
if page==pages[0]:
    for col,label,v in zip(st.columns(3),['当日有价股票','候选因子','所选因子有效股票'],[c.iloc[-1].count(),len(a),len(last)]):
        col.metric(label,v)
    st.subheader("当日因子得分 · 降序")
    st.dataframe(last.rename(key))
    st.line_chart(c.pct_change(fill_method=None).mean(axis=1).rename("等权日收益"))
elif page==pages[1]:
    st.subheader(s+' · 收盘价')
    st.line_chart(c[s])
    st.bar_chart(p['v'][s].rename('成交量'))
    st.line_chart(x[s].rename(key))
    st.info('DEMO · 以下财务示例与所选公司无关。新闻、SEC 原文待接入。')
    t=dict(revenue=120,gross=50,operating=25,net=18,assets=200,equity=100,current_assets=80,current_liabilities=40,debt=35,cfo=23,capex=8)
    b=dict(revenue=100,assets=180,equity=90)
    st.dataframe(pd.DataFrame({'公式':METRICS,'示例比值':metrics(t,b)}))
    with st.expander('模拟输入与 SEC 字段'):
        st.json(dict(current=t,prior=b,tags=TAGS))
elif page==pages[2]:
    st.subheader(key+' · '+name)
    st.code(formula)
    st.write('R 横截面百分位 · T 滚动百分位 · ρ 滚动相关 · Δ 差分 · r 收盘日收益。O/H/L/C/V 为开高低收量。')
    st.dataframe(pd.DataFrame([dict(ID=k,窗口=d,含义=m,公式=f) for k,(d,m,f,_) in a.items()]))
    st.line_chart(rank(x)[s].rename('当日百分位'))
elif page==pages[3]:
    st.caption('收盘产生信号，次日开盘进入。每天至少 10 对样本。Spread 为两端约 20% 的平均收益差，未扣成本。')
    def stats(e):
        i=e.IC.dropna()
        return {'有效日':len(i),'Mean IC':i.mean(),'ICIR':i.mean()/i.std() if i.std()>0 else None,'Spread':e.Spread.mean(),'Coverage':e.Coverage.mean()}
    st.dataframe(pd.DataFrame({k:stats(evaluate(z,p['o'],n)) for k,(_,_,_,z) in a.items()}).T)
    st.line_chart(pd.DataFrame({'IC':ev.IC,'20日均值':ev.IC.rolling(20).mean()}))
    st.bar_chart(ev.Spread)
    st.dataframe(ev.tail(15))
elif page==pages[4]:
    threshold=st.slider('上穿百分位阈值',50,99,95)/100
    pct=rank(x).where(x.count(axis=1)>=10)
    hit=((pct>threshold)&(pct.shift()<=threshold)).stack()
    if hit.any():
        st.dataframe(hit[hit].rename('上穿').reset_index().set_axis(['日期','股票','上穿'],axis=1).tail(50))
    else:
        st.info('没有有效上穿，检查样本数与历史长度。')
    st.caption('仅展示最近 50 条研究提醒，未发送外部通知。')
elif page==pages[5]:
    st.info('DEMO · 本地规则回复，尚未连接 LLM。输入“排名”或“公式”。')
    if q:=st.chat_input('询问当前因子'):
        st.chat_message('user').write(q)
        st.chat_message('assistant').write(last.head() if '排名' in q else f'{key} · {name} · {formula}')
else:
    st.info('DEMO · 日志预览，未接入自主 Agent 或写入档案。')
    st.subheader('每日总结')
    st.write(f'{key} 当日有效 {len(last)} 只，已成熟且可评价的 {n} 日 IC 共 {ev.IC.count()} 天。')
    st.subheader('建议研究 · Proposed')
    st.write(f'在独立留出期比较 {key} 的 1、5、10 日 Rank IC，与零相关基准比较，并报告覆盖率及成本。')
