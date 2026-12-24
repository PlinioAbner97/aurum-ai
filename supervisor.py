"""Research-only scoring. Historical selection is exploratory, not a probability."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import math
# development R, holdout R, holdout PF, holdout trades, holdout drawdown R
PROFILE={('H4','Breakout'):(33.539,62.024,1.354,296,12.964),('H1','FVG'):(53.63,35.432,1.13,427,21.211),('H4','BOS / CHoCH'):(20.384,34.599,1.168,332,22.994),('M5','Order block'):(26.66,20.191,1.175,185,10.558),('H4','Order block'):(29.051,14.592,1.104,219,20.568),('M15','Mean reversion'):(6.899,22.763,1.101,352,18.873),('H4','Trend'):(5.332,22.815,1.07,507,23.359),('H1','Trend'):(2.957,24.159,1.073,516,24.558),('H1','Breakout'):(14.982,7.96,1.043,283,19.94)}
def session(now):
    dt=datetime.fromtimestamp(now,timezone.utc)
    zones=[('Asia','Asia/Tokyo',9,18),('London','Europe/London',8,17),('New York','America/New_York',8,17)]
    return [n for n,z,a,b in zones if a<=dt.astimezone(ZoneInfo(z)).hour<b] if dt.weekday()<5 else []
def decide(frames, bid, ask, fresh, now):
    result=dict(decision='WAIT',reason='No qualifying research consensus',score=0,session=session(now),agents=[],setup=None,regimes={})
    if not fresh or not all(math.isfinite(x) for x in (bid,ask)) or ask<bid:
        result['reason']='Stale or invalid feed'; return result
    totals={'BUY':0.,'SELL':0.}; active={'BUY':[],'SELL':[]}
    for (tf,name),(dev,net,pf,n,dd) in PROFILE.items():
        f=frames[tf]; vote=f['votes'].get(name,'NEUTRAL'); regime=f['regime']; atr=f['atr']; result['regimes'][tf]=regime
        weight=min(1.,max(0.,(pf-1)*3))*min(1.,n/300)*min(1.,net/max(dd,1)/2)
        compatible=regime=='TREND' if name in ('Trend','Breakout') else regime!='TREND' if name=='Mean reversion' else True
        eligible=compatible and math.isfinite(atr) and atr>0 and ask-bid<=.15*atr
        result['agents'].append(dict(name=name,timeframe=tf,vote=vote,weight=round(weight,3),eligible=eligible,profit_factor=pf,holdout_R=net))
        if eligible and vote in totals: totals[vote]+=weight; active[vote].append((tf,name,weight,atr))
    side=max(totals,key=totals.get); other='SELL' if side=='BUY' else 'BUY'; total=sum(totals.values()); score=totals[side]/total if total else 0
    result.update(score=round(score,3),buy_weight=round(totals['BUY'],3),sell_weight=round(totals['SELL'],3))
    if len({x[0] for x in active[side]})<2 or totals[side]<.35 or score<.75: return result
    tf,name,weight,atr=max(active[side],key=lambda x:x[2]); entry=ask if side=='BUY' else bid; sign=1 if side=='BUY' else -1; dist=1.5*atr
    result.update(decision=side,reason='Exploratory weighted agreement across timeframes; not validated as a portfolio',setup=dict(side=side,entry=round(entry,2),sl=round(entry-sign*dist,2),tp=round(entry+sign*2*dist,2),reason=f'Research only: {name} {tf} ATR'))
    return result
