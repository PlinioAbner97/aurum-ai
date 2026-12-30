import os, secrets, time
import numpy as np
from analytics import evaluate
from supervisor import decide
from collections import deque
import math
import threading
from macro import worker, snapshot, gate
from memory import record, status as memory_status, update_risk, reset_capital, update_adaptive, pause_execution
log=deque(maxlen=50)
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pathlib import Path
app=FastAPI(title='Aurum AI — research only')
from shadow_api import router as shadow_router
app.include_router(shadow_router)
@app.on_event('startup')
def start_macro():
    threading.Thread(target=worker,daemon=True).start()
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
    tick_time:float | None = None
    bid:float=Field(gt=0)
    ask:float=Field(gt=0)
    frames:dict[str,list[Candle]]
@app.get('/')
def home(): return FileResponse(root/'static/index.html')
@app.get('/api/state')
def read():
    s=dict(state)
    if time.time()-s.get('received',0)>90: s.update(status='Feed offline or stale',signal='NO TRADE',setup=None,bias='NEUTRAL',agents=[],supervisor={'decision':'WAIT','reason':'Feed offline or stale','agents':[],'log':[]})
    s['macro']=snapshot()
    s['memory']=memory_status()
    s['safety']={'paper_enabled':os.getenv('PAPER_ENABLED')=='true','paused':s['memory'].get('safety_paused',True),'feed_fresh':s.get('status')=='Feed received' and -5<=time.time()-s.get('tick_time',0)<=90,'memory_connected':s['memory'].get('status')=='Connected','calendar_verified':s['macro'].get('calendar_status') in ('Manually verified','Published schedule') and s['macro'].get('fresh',False),'macro_blocked':s['macro'].get('blocked',True)}
    if s.get('supervisor') and s['macro']['blocked'] and s['supervisor'].get('decision') in ('BUY','SELL'):
        s['supervisor']=gate(dict(s['supervisor']),s['macro']); s['setup']=None
    return s
@app.post('/api/feed')
def feed(data:Feed, x_bridge_token:str=Header(default='')):
    token=os.getenv('BRIDGE_TOKEN','')
    if not token or not secrets.compare_digest(token,x_bridge_token): raise HTTPException(401,'Invalid token')
    if not data.symbol.upper().startswith('XAUUSD') or data.ask<data.bid: raise HTTPException(422,'Invalid quote')
    agents=[]; votes=[]; valid=set(); candidates={}; atrs={}; frames={}
    for tf in ('M5','M15','H1','H4'):
        bars=data.frames.get(tf,[])[-60:]
        if len(bars)<60 or any(not all(math.isfinite(x) for x in (b.open,b.high,b.low,b.close)) or b.high<max(b.open,b.close,b.low) or b.low>min(b.open,b.close) for b in bars) or any(a.time>=b.time for a,b in zip(bars,bars[1:])): continue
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
        frames[tf]=dict(votes={**candidates[tf],'Trend':trend,'Breakout':breakout,'Mean reversion':revert,'Liquidity':sweep},atr=atr,regime=next(d for n,v,d in extra if n=='Regime'))
        if tf in ('M15','H1','H4'): votes.append(trend)
    fresh=data.tick_time is not None and math.isfinite(data.tick_time) and -5<=time.time()-data.tick_time<=90 and len(valid)==4 and all(data.frames.get(tf) and 0<=time.time()-data.frames[tf][-1].time<=seconds for tf,seconds in [('M5',900),('M15',2700),('H1',10800),('H4',43200)])
    bias=votes[0] if len(votes)==3 and len(set(votes))==1 else 'NEUTRAL'
    sup=decide(frames,data.bid,data.ask,fresh,time.time())
    macro=snapshot()
    sup=gate(sup,macro)
    setup=sup['setup']
    signature=(sup['decision'],sup['reason'])
    if not log or tuple(log[-1]['signature'])!=signature:
        log.append(dict(time=int(time.time()),signature=signature,decision=sup['decision'],reason=sup['reason']))
    sup['log']=list(log)
    state.update(supervisor=sup,setup=setup,status='Feed received' if fresh else 'Market data stale',received=time.time(),tick_time=data.tick_time or 0,symbol=data.symbol,bid=data.bid,ask=data.ask,spread=round(data.ask-data.bid,4),agents=agents,bias=bias if fresh else 'NEUTRAL',signal='NO TRADE')
    record(sup,data.bid,data.ask,time.time(),data.frames['M5'][-1].time if data.frames.get('M5') else 0,fresh,macro, data.tick_time)
    return {'ok':True}

@app.post('/api/risk-settings')
def save_risk(values:dict, x_admin_token:str=Header(default='')):
    token=os.getenv('RISK_ADMIN_TOKEN','')
    if not token or not secrets.compare_digest(token,x_admin_token): raise HTTPException(401,'Invalid admin token')
    try: return update_risk(values)
    except ValueError as e: raise HTTPException(422,str(e))
    except RuntimeError as e: raise HTTPException(409,str(e))
    except Exception: raise HTTPException(503,'Settings not confirmed; check memory connection')

@app.post('/api/capital-reset')
def save_capital(values:dict, x_admin_token:str=Header(default='')):
    token=os.getenv('RISK_ADMIN_TOKEN','')
    if not token or not secrets.compare_digest(token,x_admin_token): raise HTTPException(401,'Invalid admin token')
    try:
        if set(values)!={'capital'}: raise ValueError('Capital required')
        return reset_capital(values['capital'])
    except ValueError as e: raise HTTPException(422,str(e))
    except RuntimeError as e: raise HTTPException(409,str(e))
    except Exception: raise HTTPException(503,'Reset not confirmed; reload state before retrying')

@app.post('/api/adaptive-risk')
def save_adaptive(values:dict, x_admin_token:str=Header(default='')):
    token=os.getenv('RISK_ADMIN_TOKEN','')
    if not token or not secrets.compare_digest(token,x_admin_token): raise HTTPException(401,'Invalid admin token')
    try: return update_adaptive(values)
    except ValueError as e: raise HTTPException(422,str(e))
    except RuntimeError as e: raise HTTPException(409,str(e))
    except Exception: raise HTTPException(503,'Save not confirmed; reload state')

@app.post('/api/safety/pause')
def safety_pause(x_admin_token:str=Header(default='')):
    token=os.getenv('RISK_ADMIN_TOKEN','')
    if not token or not secrets.compare_digest(token,x_admin_token): raise HTTPException(401,'Invalid admin token')
    try: return pause_execution()
    except RuntimeError as e: raise HTTPException(409,str(e))
    except Exception: raise HTTPException(503,'Pause not confirmed; disable PAPER_ENABLED in Render')
