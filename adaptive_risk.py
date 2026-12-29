"""Review-only risk proposals, never applied automatically."""
import math
from learning import metrics

def proposal(s, base, policy):
    trades=s.get('trades',[]); m=metrics(trades[-100:]); n=m['trades']; target=base; reason='Insufficient evidence; keep current risk'
    peak=equity=float(s.get('initial_balance',50.))
    for t in trades:
        equity+=t['pnl']; peak=max(peak,equity)
    dd=100*(peak-equity)/peak if peak>0 else 100
    if policy['mode']=='adaptive':
        if dd>=5 or (n>=50 and (m['expectancy_r'] is None or m['expectancy_r']<=0)):
            target=base*.5; reason='Drawdown or weak expectancy: review reduction'
        elif n>=100 and m['profit_factor'] is not None and m['profit_factor']>=1.3 and m['expectancy_r'] is not None and m['expectancy_r']>0 and dd<2:
            target=base+0.25; reason='Candidate for manual review and unseen-data validation'
    else: reason='Manual mode; no adaptive proposal'
    target=round(min(policy['max_risk'],max(policy['min_risk'],target)),4) if policy['mode']=='adaptive' else base
    return dict(policy=policy,current_risk=base,proposed_risk=target,reason=reason,samples=n,current_drawdown_pct=round(dd,2),automatic=False)

def validate(p, base, daily):
    if set(p)!={'mode','min_risk','max_risk'} or p['mode'] not in ('manual','adaptive'): raise ValueError('Manual or adaptive only; autonomous locked')
    lo,hi=p['min_risk'],p['max_risk']
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (lo,hi)) or not .1<=lo<=base<=hi<=min(10,daily): raise ValueError('Bounds must contain current risk and stay within daily limit')
    return dict(p)
