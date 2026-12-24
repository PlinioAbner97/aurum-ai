import argparse, json, csv, math
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from analytics import evaluate

NAMES=['Structure','BOS / CHoCH','FVG','Order block','Trend','Breakout','Mean reversion','Liquidity']
def signals(bars):
    extra,atr=evaluate(bars)
    c,h,l=[np.array([getattr(b,k) for b in bars]) for k in ('close','high','low')]
    fast=c[-20:].mean(); slow=c[-50:].mean(); sd=c[-20:].std(); z=(c[-1]-fast)/sd if sd else 0
    d={n:v for n,v,_ in extra}
    d.update({'Trend':'BUY' if fast>slow else 'SELL' if fast<slow else 'NEUTRAL','Breakout':'BUY' if c[-1]>max(h[-21:-1]) else 'SELL' if c[-1]<min(l[-21:-1]) else 'NEUTRAL','Mean reversion':'BUY' if z<-2 else 'SELL' if z>2 else 'NEUTRAL','Liquidity':'BUY' if l[-1]<min(l[-21:-1]) and c[-1]>min(l[-21:-1]) else 'SELL' if h[-1]>max(h[-21:-1]) and c[-1]<max(h[-21:-1]) else 'NEUTRAL'})
    return d,atr

def simulate(bars, cached, name, start, end, point, slip, commission):
    trades=[]; i=start
    while i<end-1:
        votes,atr=cached[i-1]; side=votes[name]; b=bars[i]; spread=b.spread*point
        if side=='NEUTRAL' or atr<=0 or spread<0 or spread>0.15*atr: i+=1; continue
        sign=1 if side=='BUY' else -1; dist=1.5*atr
        entry=b.open+(spread if sign==1 else 0)+sign*slip
        stop=entry-sign*dist; target=entry+sign*2*dist
        j=i; reason='timeout'
        for j in range(i,min(i+48,end)):
            x=bars[j]; adj=x.spread*point if sign==-1 else 0
            op,hi,lo,cl=[getattr(x,k)+adj for k in ('open','high','low','close')]
            stop_hit=lo<=stop if sign==1 else hi>=stop
            tp_hit=hi>=target if sign==1 else lo<=target
            if stop_hit:
                exit_price=min(op,stop) if sign==1 else max(op,stop); reason='stop'; break
            if tp_hit: exit_price=target; reason='target'; break
            exit_price=cl
        r=(sign*(exit_price-sign*slip-entry)-commission)/dist
        trades.append(dict(strategy=name,entry_time=b.time,exit_time=bars[j].time,side=side,r=float(r),reason=reason)); i=j+1
    return trades

def metrics(trades):
    r=np.array([t['r'] for t in trades]); eq=np.r_[0,np.cumsum(r)]; loss=-r[r<0].sum(); gain=r[r>0].sum()
    return dict(trades=len(r),win_pct=round(100*float(np.mean(r>0)),2) if len(r) else None,net_R=round(float(r.sum()),3),profit_factor=round(float(gain/loss),3) if loss else None,max_drawdown_R=round(float(max(np.maximum.accumulate(eq)-eq)),3))

def run(bars,point,slip,commission):
    if len(bars)<500: raise ValueError('Need at least 500 closed candles')
    if any(b.spread<0 or not all(math.isfinite(getattr(b,k)) for k in ('open','high','low','close')) or b.low>min(b.open,b.close) or b.high<max(b.open,b.close) for b in bars) or any(a.time>=b.time for a,b in zip(bars,bars[1:])): raise ValueError('Invalid candle data')
    cached={i:signals(bars[i-59:i+1]) for i in range(59,len(bars)-1)}
    cut=int(len(bars)*.7); rows=[]; alltr=[]
    for name in NAMES:
        for label,start,end in [('development',60,cut),('holdout',cut,len(bars))]:
            tr=simulate(bars,cached,name,start,end,point,slip,commission); rows.append(dict(strategy=name,period=label,**metrics(tr))); alltr.extend(dict(period=label,**t) for t in tr)
    return rows,alltr

def main():
    p=argparse.ArgumentParser(); p.add_argument('--symbol',default='XAUUSD'); p.add_argument('--bars',type=int,default=20000); p.add_argument('--timeframe',choices=['M5','M15','H1','H4'],default='M15'); p.add_argument('--slippage',type=float,required=True,help='Price units per fill'); p.add_argument('--commission',type=float,required=True,help='Round-trip commission in price units per ounce'); p.add_argument('--out',default='backtest_results'); a=p.parse_args()
    if min(a.slippage,a.commission)<0 or not 500<=a.bars<=300000: p.error('Invalid costs or bar count')
    import MetaTrader5 as mt5
    if not mt5.initialize(): raise RuntimeError(mt5.last_error())
    try:
        if not mt5.symbol_select(a.symbol,True): raise RuntimeError('Symbol unavailable')
        info=mt5.symbol_info(a.symbol); rates=mt5.copy_rates_from_pos(a.symbol,getattr(mt5,'TIMEFRAME_'+a.timeframe),1,a.bars)
        if rates is None or info is None: raise RuntimeError(mt5.last_error())
        point=info.point
    finally: mt5.shutdown()
    bars=[SimpleNamespace(**{k:float(x[k]) if k!='time' else int(x[k]) for k in ('time','open','high','low','close','spread')}) for x in rates]
    rows,trades=run(bars,point,a.slippage,a.commission); out=Path(a.out); out.mkdir(exist_ok=True,parents=True)
    report=dict(symbol=a.symbol,timeframe=a.timeframe,bars=len(bars),first_utc=bars[0].time,last_utc=bars[-1].time,point=point,slippage=a.slippage,commission=a.commission,results=rows)
    (out/'report.json').write_text(json.dumps(report,indent=2));
    for filename,data in [('summary.csv',rows),('trades.csv',trades)]:
        if data:
            with (out/filename).open('w',newline='') as f: w=csv.DictWriter(f,fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
    for row in rows: print(row)
    print('Saved:',out.resolve())
if __name__=='__main__': main()
