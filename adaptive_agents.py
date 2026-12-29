"""Review-only agent diagnostics; shared outcomes are not causal evidence."""
from learning import metrics

def review(state):
    groups={}
    for trade in state.get('trades',[]):
        for agent in set(trade.get('agents',[])):
            groups.setdefault(agent,[]).append(trade)
    result={}
    for agent, trades in sorted(groups.items()):
        recent=metrics(trades[-50:]); prior=metrics(trades[-100:-50]); action='COLLECT'; reason='Need 100 attributed trades in two chronological windows'
        if len(trades)>=100 and recent['expectancy_r'] is not None and prior['expectancy_r'] is not None:
            if recent['expectancy_r']<0 and recent['profit_factor'] is not None and recent['profit_factor']<1:
                action='REVIEW REDUCTION'; reason='Recent negative expectancy and PF below 1'
            elif all(m['expectancy_r']>0 and m['profit_factor'] is not None and m['profit_factor']>=1.3 for m in (prior,recent)):
                action='VALIDATE CANDIDATE'; reason='Both windows positive; independent validation required'
            else: action='HOLD'; reason='Mixed or insufficient evidence for change'
        result[agent]=dict(total=len(trades),recent=recent,prior=prior,action=action,reason=reason)
    return dict(mode='Review only',automatic=False,agents=result)
