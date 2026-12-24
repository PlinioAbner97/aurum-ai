import os, secrets, time
import numpy as np
from analytics import evaluate
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pathlib import Path
app=FastAPI(title='Aurum AI — research only')
root=Path(__file__).parent
app.mount('/static',StaticFiles(directory=root/'static'),name='static')
state={'status':'Waiting for MT5','agents':[], 'signal':'NO TRADE'}
class Candle(BaseModel):
    time:int
    open:float
    high:float
    low:float
    close:float
class Feed(BaseModel):
    symbol:str
    bid:float=Field(gt=0)
    ask:float=Field(gt=0)
    frames:dict[str,list[Candle]]
@app.get('/')
def home(): return FileResponse(root/'static/index.html')
@app.get('/api/state')
def read():
    s=dict(state)
    if time.time()-s.get('received',0)>90: s.update(status='Feed offline or stale',signal='NO TRADE',setup=None,bias='NEUTRAL',agents=[])
    return s
@app.post('/api/feed')
def feed(data:Feed, x_bridge_token:str=Header(default='')):
    token=os.getenv('BRIDGE_TOKEN','')
    if not token or not secrets.compare_digest(token,x_bridge_token): raise HTTPException(401,'Invalid token')
    if not data.symbol.upper().startswith('XAUUSD') or data.ask<data.bid: raise HTTPException(422,'Invalid quote')
    agents=[]; votes=[]; valid=set(); candidates={}; atrs={}
    for tf in ('M5','M15','H1','H4'):
        bars=data.frames.get(tf,[])
        if len(bars)<60 or any(b.high<max(b.open,b.close,b.low) or b.low>min(b.open,b.close) for b in bars) or any(a.time>=b.time for a,b in zip(bars,bars[1:])): continue
        valid.add(tf)
        extra,atr=evaluate(bars); atrs[tf]=atr
        candidates[tf]={name:vote for name,vote,detail in extra}
        for name,vote,detail in extra: agents.append(dict(name=name+" "+tf,vote=vote,detail=detail))
        c=np.array([b.close for b in bars]); h=np.array([b.high for b in bars]); l=np.array([b.low for b in bars]);
        fast=c[-20:].mean(); slow=c[-50:].mean(); trend='BUY' if fast>slow else 'SELL' if fast<slow else 'NEUTRAL'
        breakout='BUY' if c[-1]>max(h[-21:-1]) else 'SELL' if c[-1]<min(l[-21:-1]) else 'NEUTRAL'
        sd=c[-20:].std(); z=float((c[-1]-fast)/sd) if sd else 0
        revert='BUY' if z< -2 else 'SELL' if z>2 else 'NEUTRAL'
        sweep='BUY' if l[-1]<min(l[-21:-1]) and c[-1]>min(l[-21:-1]) else 'SELL' if h[-1]>max(h[-21:-1]) and c[-1]<max(h[-21:-1]) else 'NEUTRAL'
        for name,v,detail in [('Trend',trend,'SMA 20/50'),('Breakout',breakout,'20-bar range'),('Mean reversion',revert,f'Z-score {z:.2f}'),('Liquidity',sweep,'Range sweep heuristic')]: agents.append({'name':name+' '+tf,'vote':v,'detail':detail})
        if tf in ('M15','H1','H4'): votes.append(trend)
    fresh=len(valid)==4 and all(data.frames.get(tf) and 0<=time.time()-data.frames[tf][-1].time<=seconds for tf,seconds in [('M5',900),('M15',2700),('H1',10800),('H4',43200)])
    bias=votes[0] if len(votes)==3 and len(set(votes))==1 else 'NEUTRAL'
    setup=None
    if fresh and bias in ('BUY','SELL') and candidates['M15']['BOS / CHoCH']==bias and candidates['M15']['Structure']==bias and atrs['M15']>0:
        entry=data.ask if bias=='BUY' else data.bid
        distance=1.5*atrs['M15']; sign=1 if bias=='BUY' else -1
        if data.ask-data.bid<=distance*0.1:
            setup=dict(side=bias,entry=round(entry,2),sl=round(entry-sign*distance,2),tp=round(entry+sign*2*distance,2),reason='Aligned trend and M15 structure break; unvalidated hypothesis')
    state.update(setup=setup,status='Feed received' if fresh else 'Market data stale',received=time.time(),symbol=data.symbol,bid=data.bid,ask=data.ask,spread=round(data.ask-data.bid,4),agents=agents,bias=bias if fresh else 'NEUTRAL',signal='NO TRADE')
    return {'ok':True}
