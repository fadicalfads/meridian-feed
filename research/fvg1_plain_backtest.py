"""FVG1 plain backtest (research only; never places trades).
Takes FVG1 (first 15m FVG whose first candle starts 07:00-10:00 UK) in its own direction, no raid or DXY filter.
A = market entry at the close of the gap's third candle; B = limit at the gap's near edge, fills until 11:00 UK.
Stop 1 pip beyond candle 1; target 1R or 2R; anything open is closed at 12:00 UK; 1 pip cost per trade.
15m candles only: if stop and target fall in the same candle it counts as a loss.
Input: folder with Twelve Data 15min exports GBPUSD_a/b/c.txt and EURUSD_a/b/c.txt (Australia/Sydney timestamps).
Run:  python3 -B research/fvg1_plain_backtest.py <data folder> [--csv research/fvg1_plain_backtest_trades.csv]
"""
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fvg1_paper import read, first_fvg
PIP=1e-4; COST=1.0
def load(p):
    d = pd.concat([read(sys.argv[1], f'{p}_{k}.txt') for k in 'abc'])
    return d[~d.index.duplicated()].sort_index()
def sim(bars, s, entry, stop, tp, start, fill_by=None):
    b = bars[(bars.index >= start) & (bars.index < start.normalize()+pd.Timedelta(hours=12))]
    k0 = 0
    if fill_by is not None:   # limit order
        k0 = next((k for k,(t,x) in enumerate(b.iterrows()) if t < fill_by and ((x.low<=entry) if s==1 else (x.high>=entry))), None)
        if k0 is None: return 'nofill', 0.0
    risk = abs(entry-stop)/PIP
    for k,(t,x) in enumerate(b.iloc[k0:].iterrows()):
        hs = (x.low<=stop) if s==1 else (x.high>=stop)
        ht = (x.high>=tp) if s==1 else (x.low<=tp)
        if fill_by is not None and k==0 and ht and not hs:  # fill bar: can't know order, ignore target on fill bar
            ht=False
        if hs: return 'loss', -risk-COST
        if ht: return 'win', abs(tp-entry)/PIP-COST
    if len(b)==0: return 'nodata', 0.0
    return 'time', (b.close.iloc[-1]-entry)*s/PIP-COST
rows=[]
for p in ['GBPUSD','EURUSD']:
    g = load(p); g = g[g.index.dayofweek<5]
    for day in sorted(set(g.index.normalize())):
        dstr=str(day.date()); today=g[g.index.normalize()==day]
        if (today.index >= day+pd.Timedelta(hours=7)).sum() < 18: continue
        f = first_fvg(today, dstr)
        if f is None: rows.append(dict(pair=p,date=dstr,fvg=False)); continue
        s=f['side']; stop=f['c1']-s*PIP; formed=f['t']+pd.Timedelta(minutes=45)
        mkt = today.loc[f['t']+pd.Timedelta(minutes=30),'close']
        r=dict(pair=p,date=dstr,fvg=True,t=f['t'].strftime('%H:%M'),side=s)
        for R in (1,2):
            # A: market entry when gap completes
            risk=abs(mkt-stop)/PIP
            r[f'A{R}_risk']=risk
            r[f'A{R}']=sim(today,s,mkt,stop,mkt+s*R*risk*PIP,formed) if (mkt-stop)*s>0 else ('bad',0.0)
            # B: limit at gap near edge, fills until 11:00
            e=f['near']; risk=abs(e-stop)/PIP; r[f'B{R}_risk']=risk
            r[f'B{R}']=sim(today,s,e,stop,e+s*R*risk*PIP,formed,day+pd.Timedelta(hours=11))
        rows.append(r)
df=pd.DataFrame(rows)
print('days:', df.groupby('pair').date.nunique().to_dict(), df.date.min(), '->', df.date.max())
print('no FVG1 07-10:', (~df.fvg).sum())
print(df[df.date=='2026-12-11'][['pair','t','side']].to_string())
t=df[df.fvg]
for v,name in [('A2','Market entry, 2R'),('A1','Market entry, 1R'),('B2','Limit at gap edge, 2R'),('B1','Limit at gap edge, 1R')]:
    print(f'\n== {name}')
    for pair in ['GBPUSD','EURUSD','ALL']:
        x=t if pair=='ALL' else t[t.pair==pair]
        o=x[v].apply(lambda z:z[0]); pn=x[v].apply(lambda z:z[1]); tr=o.isin(['win','loss','time'])
        rk=x[v+'_risk'][tr]
        print(f"{pair}: trades {tr.sum()}  win {(o=='win').sum()} loss {(o=='loss').sum()} time-exit {(o=='time').sum()} nofill {(o=='nofill').sum()} | win% {100*(o=='win').sum()/max(tr.sum(),1):.0f} | net {pn[tr].sum():+.0f} pips, avg {pn[tr].mean():+.1f} | avg risk {rk.mean():.1f}p | net R {(pn[tr]/rk).sum():+.1f}")
if '--csv' in sys.argv:
    out=df.copy()
    for v in ['A1','A2','B1','B2']:
        if v in out:
            out[v+'_outcome']=out[v].apply(lambda z: z[0] if isinstance(z,tuple) else '')
            out[v+'_pips']=out[v].apply(lambda z: round(z[1],1) if isinstance(z,tuple) else '')
            out[v+'_risk']=out[v+'_risk'].round(1)
            out=out.drop(columns=v)
    out['side']=out['side'].map({1:'BUY',-1:'SELL'})
    out.to_csv(sys.argv[sys.argv.index('--csv')+1],index=False)
