"""FVG1 paper test (London) - logs today's setup for GBP/USD and EUR/USD. Research only; never places trades.

Rule (M1EDGE, corrected 8 Dec 2026):
  1. London (from 07:00 UK) raids the Asia high/low (00:00-07:00 UK) or the previous UK day's high/low by >= 5 pips
     on the side opposite to FVG1, before FVG1's first candle closes.
  2. FVG1 = first 15-minute fair value gap whose first candle starts at or after 07:00 UK (and before 10:00).
  3. DXY's own FVG1 (synthetic DXY from 6 pairs, ICE weights) points the matching way (DXY bearish -> buy the pair).
  4. Limit at the gap's near edge, placed once BOTH gaps have formed (first candle + 45 min); fills until 11:00 UK;
     stop 1 pip beyond candle 1 (risk 3-30 pips); target 2R; otherwise closed at 12:00 UK. 1 pip cost.

Input: a folder of Twelve Data exports (semicolon lines "datetime;open;high;low;close", newest first is fine),
timestamps in Australia/Sydney time (how this Twelve Data feed reports forex):
  GBPUSD_15.txt EURUSD_15.txt                                                  (15min, outputsize 150: Asia + previous day)
  GBPUSD_1.txt EURUSD_1.txt USDJPY_1.txt USDCAD_1.txt USDSEK_1.txt USDCHF_1.txt (1min, outputsize 320: 07:00-12:15 UK)
DXY is built minute by minute from the six pairs (as in the 5-year backtest), then grouped into 15-minute candles;
the trade is followed on 5-minute candles built from the 1-minute data.
Run:  python3 research/fvg1_paper.py <input folder> <YYYY-MM-DD> [--csv research/fvg1_paper.csv]
"""
import sys, os, csv
import pandas as pd, numpy as np

PIP = 1e-4; COST = 1.0; MIN_RAID = 5.0
W = {'EURUSD': -0.576, 'USDJPY': 0.136, 'GBPUSD': -0.119, 'USDCAD': 0.091, 'USDSEK': 0.042, 'USDCHF': 0.036}
COLS = ['date', 'pair', 'fvg1_time', 'side', 'gap_near', 'gap_far', 'raid_pips', 'raid_level', 'dxy_fvg1_time', 'dxy_side',
        'dxy_agrees', 'signal', 'place_time', 'entry', 'stop', 'target', 'risk_pips', 'filled', 'fill_time', 'outcome', 'pips_net', 'note']


def read(folder, name):
    f = os.path.join(folder, name)
    if not os.path.exists(f): return None
    rows = []
    for ln in open(f, encoding='utf-8'):
        p = ln.strip().split(';')
        if len(p) < 5 or not p[1][:1].isdigit(): continue
        rows.append((p[0], *map(float, p[1:5])))
    d = pd.DataFrame(rows, columns=['t', 'open', 'high', 'low', 'close'])
    d.index = pd.to_datetime(d.t).dt.tz_localize('Australia/Sydney').dt.tz_convert('Europe/London').dt.tz_localize(None)
    return d[['open', 'high', 'low', 'close']].sort_index()


def first_fvg(g, day):
    t0, t1 = pd.Timestamp(f'{day} 07:00'), pd.Timestamp(f'{day} 10:00')
    H, L, T = g.high.values, g.low.values, g.index
    for i in range(2, len(g)):
        if T[i - 2] < t0: continue
        if T[i - 2] >= t1: return None
        if T[i] - T[i - 2] != pd.Timedelta(minutes=30): continue   # need three consecutive 15m candles
        if L[i] > H[i - 2]: return dict(t=T[i - 2], side=1, near=L[i], far=H[i - 2], c1=L[i - 2])
        if H[i] < L[i - 2]: return dict(t=T[i - 2], side=-1, near=H[i], far=L[i - 2], c1=H[i - 2])
    return None


def synth_dxy(m15):
    cl = pd.concat({p: m15[p][['open', 'high', 'low', 'close']] for p in W}, axis=1).dropna()
    k = 50.14348112
    o = k * np.prod([cl[(p, 'open')] ** w for p, w in W.items()], axis=0)
    c = k * np.prod([cl[(p, 'close')] ** w for p, w in W.items()], axis=0)
    hi = k * np.prod([(cl[(p, 'low')] if w < 0 else cl[(p, 'high')]) ** w for p, w in W.items()], axis=0)
    lo = k * np.prod([(cl[(p, 'high')] if w < 0 else cl[(p, 'low')]) ** w for p, w in W.items()], axis=0)
    return pd.DataFrame({'open': o, 'high': np.maximum(hi, np.maximum(o, c)), 'low': np.minimum(lo, np.minimum(o, c)), 'close': c}, index=cl.index)


def run(folder, day):
    day = str(pd.Timestamp(day).date())
    agg = {'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last'}
    m15 = {p: read(folder, f'{p}_15.txt') for p in ['GBPUSD', 'EURUSD']}
    m1 = {p: read(folder, f'{p}_1.txt') for p in W}
    m5 = {p: (None if v is None else v.resample('5min', label='left', closed='left').agg(agg).dropna()) for p, v in m1.items()}
    out = []
    dxy_f = None; note_dxy = ''
    if all(v is not None for v in m1.values()):
        dxy = synth_dxy(m1).resample('15min', label='left', closed='left').agg(agg).dropna()
        dxy_f = first_fvg(dxy[dxy.index.normalize() == pd.Timestamp(day)], day)
    else:
        note_dxy = 'missing DXY pair data'
    for pair, short in [('GBPUSD', 'GU'), ('EURUSD', 'EU')]:
        r = dict.fromkeys(COLS, ''); r.update(date=day, pair=short)
        g15, g5 = m15.get(pair), m5.get(pair)
        if g15 is None or g5 is None:
            r['note'] = 'missing data'; out.append(r); continue
        today = g15[g15.index.normalize() == pd.Timestamp(day)]
        prevd = g15[g15.index.normalize() < pd.Timestamp(day)]
        prevd = prevd[prevd.index.dayofweek < 5]
        f = first_fvg(today, day)
        if f is None:
            r['note'] = 'no FVG1 07:00-10:00'; out.append(r); continue
        s = f['side']
        asia = today[today.index < pd.Timestamp(f'{day} 07:00')]
        pdd = prevd[prevd.index.normalize() == prevd.index.normalize().max()] if len(prevd) else prevd
        win = today[(today.index >= pd.Timestamp(f'{day} 07:00')) & (today.index <= f['t'])]
        cand = []
        if len(asia) >= 20:
            cand.append(('Asia ' + ('low' if s == 1 else 'high'), (asia.low.min() - win.low.min()) / PIP if s == 1 else (win.high.max() - asia.high.max()) / PIP))
        if len(pdd) >= 40:
            cand.append(('prev-day ' + ('low' if s == 1 else 'high'), (pdd.low.min() - win.low.min()) / PIP if s == 1 else (win.high.max() - pdd.high.max()) / PIP))
        lvl, raid = max(cand, key=lambda x: x[1]) if cand else ('', np.nan)
        dside = dxy_f['side'] if dxy_f else 0
        agrees = bool(dxy_f) and dside == -s
        ready = f['t'] + pd.Timedelta(minutes=45)
        place = max(ready, dxy_f['t'] + pd.Timedelta(minutes=45)) if dxy_f else ready
        stop = f['c1'] - s * PIP; entry = f['near']; risk = abs(entry - stop) / PIP
        signal = (raid >= MIN_RAID) and agrees and 3 <= risk <= 30
        r.update(fvg1_time=f['t'].strftime('%H:%M'), side='BUY' if s == 1 else 'SELL', gap_near=round(entry, 5), gap_far=round(f['far'], 5),
                 raid_pips=round(raid, 1), raid_level=lvl, dxy_fvg1_time=dxy_f['t'].strftime('%H:%M') if dxy_f else '',
                 dxy_side={1: 'UP', -1: 'DOWN', 0: ''}[dside], dxy_agrees=agrees, signal=signal, risk_pips=round(risk, 1),
                 note=note_dxy)
        if signal:
            tp = entry + s * 2 * risk * PIP
            r.update(place_time=place.strftime('%H:%M'), entry=round(entry, 5), stop=round(stop, 5), target=round(tp, 5))
            b = g5[(g5.index >= place) & (g5.index < pd.Timestamp(f'{day} 12:00'))]
            fi = next((k for k, (t, x) in enumerate(b.iterrows()) if t < pd.Timestamp(f'{day} 11:00') and ((x.low <= entry) if s == 1 else (x.high >= entry))), None)
            if fi is None:
                r.update(filled=False, outcome='no fill', pips_net=0.0)
            else:
                r.update(filled=True, fill_time=b.index[fi].strftime('%H:%M'))
                res = None
                for t, x in b.iloc[fi:].iterrows():
                    if (x.low <= stop) if s == 1 else (x.high >= stop): res = ('stop', -risk); break
                    if (x.high >= tp) if s == 1 else (x.low <= tp): res = ('target 2R', 2 * risk); break
                if res is None:
                    last = b.close.iloc[-1] if len(b) else entry
                    res = ('closed 12:00' if b.index[-1] >= pd.Timestamp(f'{day} 11:55') else 'open (data ends ' + b.index[-1].strftime('%H:%M') + ')', (last - entry) * s / PIP)
                r.update(outcome=res[0], pips_net=round(res[1] - COST, 1))
        out.append(r)
    return out


if __name__ == '__main__':
    folder, day = sys.argv[1], sys.argv[2]
    csvp = sys.argv[sys.argv.index('--csv') + 1] if '--csv' in sys.argv else None
    rows = run(folder, day)
    for r in rows:
        print(' | '.join(f'{k}={r[k]}' for k in COLS if r[k] != ''))
    if csvp:
        new = not os.path.exists(csvp)
        old = set()
        if not new:
            old = {(x['date'], x['pair']) for x in csv.DictReader(open(csvp))}
        with open(csvp, 'a', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=COLS)
            if new: w.writeheader()
            for r in rows:
                if (r['date'], r['pair']) not in old: w.writerow(r)
        print('logged to', csvp)
