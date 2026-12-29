"""Read-only attribution of closed paper trades; no automatic adjustments."""
def metrics(trades):
    n=len(trades); p=[t['pnl'] for t in trades]; r=[t['r'] for t in trades if isinstance(t.get('r'),(int,float))]; gain=sum(x for x in p if x>0); loss=-sum(x for x in p if x<0)
    equity=peak=dd=0
    for x in p:
        equity+=x; peak=max(peak,equity); dd=max(dd,peak-equity)
    return dict(trades=n,win_rate=round(100*sum(x>0 for x in p)/n,2) if n else None,profit_factor=round(gain/loss,3) if loss else None,net_pnl=round(sum(p),2),drawdown=round(dd,2),expectancy_r=round(sum(r)/len(r),3) if r else None)
def analyze(s):
    trades=s.get('trades',[]); groups={}; sessions={}; regimes={}
    for t in trades:
        for a in set(t.get('agents',[])): groups.setdefault(a,[]).append(t)
        for a in set(t.get('sessions',[]) or ['Unknown']): sessions.setdefault(a,[]).append(t)
        for tf,regime in t.get('regimes',{}).items(): regimes.setdefault(tf+' / '+regime,[]).append(t)
    agents={a:metrics(ts) for a,ts in sorted(groups.items())}
    for m in agents.values(): m['review']= 'Insufficient sample' if m['trades']<50 else 'Manual review only'
    return dict(mode='Observation only',overall=metrics(trades),agents=agents,sessions={a:metrics(ts) for a,ts in sessions.items()},regimes={a:metrics(ts) for a,ts in regimes.items()},minimum_review_trades=50)
