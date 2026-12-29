"""Single-worker paper research ledger, persisted atomically as one JSON document."""
import os,json,time,threading,math,copy
from learning import analyze
from adaptive_agents import review as agent_review
from adaptive_risk import proposal, validate
from urllib.request import Request,urlopen
from datetime import datetime,timezone
LOCK=threading.Lock()
STATUS={'status':'Waiting for feed'}
# Read once per process to limit Supabase egress; this process is the only writer.
CACHE=None
def request(method,body=None):
    url=os.environ['SUPABASE_URL'].rstrip('/')+'/rest/v1/aurum_memory?id=eq.1'
    key=os.environ['SUPABASE_SECRET_KEY']
    headers={'apikey':key,'Content-Type':'application/json','Prefer':'return=representation' if method=='GET' else 'return=minimal'}
    if not key.startswith('sb_secret_'): headers['Authorization']='Bearer '+key
    with urlopen(Request(url,data=None if body is None else json.dumps(body,allow_nan=False).encode(),headers=headers,method=method),timeout=8) as r: return json.load(r) if method=='GET' else None
def initial(): return dict(initial_balance=500.,balance=500.,trades=[],open=None,decisions=[],day='',day_start=500.,last_signal='',last_bar=0)
def config(s=None):
    defaults={'PAPER_RISK_PCT':5,'PAPER_DAILY_LOSS_PCT':10,'PAPER_CONTRACT_SIZE':100,'PAPER_LOT_STEP':.01,'PAPER_MIN_LOT':.02,'PAPER_MAX_LOT':100,'PAPER_LEVERAGE':100,'PAPER_COMMISSION_RT':7,'PAPER_SLIPPAGE':.05,'PAPER_RR':2}
    c={k:float(os.getenv(k,str(v))) for k,v in defaults.items()}
    if s is not None: c.update(s.get('risk_settings',{}))
    if not all(math.isfinite(v) and v>=0 for v in c.values()) or not all(c[k]>0 for k in defaults if k not in ('PAPER_COMMISSION_RT','PAPER_SLIPPAGE')) or not 0<c['PAPER_RISK_PCT']<=c['PAPER_DAILY_LOSS_PCT']<=100 or c['PAPER_MIN_LOT']>c['PAPER_MAX_LOT']: raise ValueError('Invalid paper settings')
    return c

def advance(s,sup,bid,ask,now,bar,fresh,macro):
    day=datetime.fromtimestamp(now,timezone.utc).date().isoformat()
    if s['day']!=day: s.update(day=day,day_start=s['balance'])
    if not fresh: return s
    t=s['open']
    if t:
        price=bid if t['side']=='BUY' else ask
        sign=1 if t['side']=='BUY' else -1
        if sign*(price-t['sl'])<=0 or sign*(price-t['tp'])>=0:
            price-=sign*t.get('slippage',0)
            pnl=round(sign*(price-t['entry'])*t['units']-t.get('commission',0),4)
            t.update(exit=price,closed=now,pnl=pnl,r=pnl/t['risk'])
            s['balance']=round(s['balance']+pnl,4); s['trades'].append(t); s['open']=None
    side=sup['decision']; setup=sup.get('setup'); sig=side+'|'+sup['reason']
    if bar!=s['last_bar'] or sig!=s['last_signal']:
        s['decisions'].append(dict(time=now,decision=side,reason=sup['reason'],agents=sup['agents'],bid=bid,ask=ask,macro=macro.get('calendar_status')))
        s['decisions']=s['decisions'][-500:]
    new=bar!=s['last_bar']
    s.update(last_bar=bar,last_signal=sig)
    if new and not t and not s['open'] and side in ('BUY','SELL') and setup and not macro.get('blocked',True) and macro.get('calendar_status') in ('Manually verified','Published schedule') and macro.get('fresh',False):
        # Explicit broker assumptions; disabled until user verifies specifications.
        if os.getenv('PAPER_ENABLED')!='true' or s.get('safety_paused',True) is not False: return s
        c=config(s); contract=c['PAPER_CONTRACT_SIZE']; step=c['PAPER_LOT_STEP']; minimum=c['PAPER_MIN_LOT']; sign=1 if side=='BUY' else -1
        slip=c['PAPER_SLIPPAGE']; commission=c['PAPER_COMMISSION_RT']; entry=(ask if side=='BUY' else bid)+sign*slip
        sl=setup['sl']; dist=sign*(entry-sl); budget=min(s['balance']*c['PAPER_RISK_PCT']/100,s['balance']-s['day_start']*(1-c['PAPER_DAILY_LOSS_PCT']/100))
        if dist<=0 or budget<=0: return s
        per_lot=(dist+slip)*contract+commission
        margin_per_lot=entry*contract/c['PAPER_LEVERAGE']
        lots=round(math.floor(min(c['PAPER_MAX_LOT'],budget/per_lot,s['balance']/(margin_per_lot+per_lot))/step+1e-10)*step,8)
        if lots>=minimum and lots>0:
            tp=entry+sign*(c['PAPER_RR']*per_lot/contract+slip+commission/contract)
            s['open']=dict(side=side,entry=entry,sl=sl,tp=tp,units=lots*contract,lots=lots,risk=per_lot*lots,margin=margin_per_lot*lots,commission=commission*lots,slippage=slip,opened=now,calendar=macro['calendar_status'],sessions=list(sup.get('session',[])),regimes=dict(sup.get('regimes',{})),agents=[a['timeframe']+' '+a['name'] for a in sup['agents'] if a['eligible'] and a['vote']==side])
    return s
def report(s):
    trades=s['trades']; peak=s.get('initial_balance',50.); equity=peak; dd=0.; agents={}
    curve=[equity]
    for t in trades:
        equity+=t['pnl']; peak=max(peak,equity); dd=max(dd,peak-equity); curve.append(round(equity,4))
        for a in t['agents']:
            x=agents.setdefault(a,dict(trades=0,pnl=0.,wins=0)); x['trades']+=1; x['pnl']+=t['pnl']; x['wins']+=int(t['pnl']>0)
    return dict(safety_paused=s.get('safety_paused',True),adaptive_agents=agent_review(s),adaptive_risk=risk_review(s),execution=dict(recent_trades=trades[-100:],equity_curve=curve[-101:],day_start=s.get('day_start'),day=s.get('day')),adaptive=analyze(s),archived_sessions=len(s.get("capital_archives",[])),status='Connected',risk_per_trade_pct=config(s)['PAPER_RISK_PCT'],daily_loss_limit_pct=config(s)['PAPER_DAILY_LOSS_PCT'],settings=config(s),initial_balance=s.get('initial_balance',50.),balance=s['balance'],closed=len(trades),wins=sum(t['pnl']>0 for t in trades),drawdown=round(dd,4),open=s['open'],decisions=len(s['decisions']),recent=s['decisions'][-10:],agents=agents,paper_enabled=os.getenv('PAPER_ENABLED')=='true',execution_mode='Virtual ledger only; published or manually verified calendar required',learning='Collecting observational results; no automatic weight changes')
def record(sup,bid,ask,now,bar,fresh,macro,tick_time=None):
    global STATUS,CACHE
    with LOCK:
        try:
            if CACHE is None:
                payload=request('GET')[0]['payload']
                if not payload: payload=initial(); request('PATCH',{'payload':payload})
                CACHE=payload
            s=copy.deepcopy(CACHE)
            if 'initial_balance' not in s and not s['trades'] and s['open'] is None and s['balance']==50.:
                s.update(initial_balance=500.,balance=500.,day_start=500.)
            if fresh and tick_time is not None and tick_time> s.get("last_tick",0):
                s["last_tick"]=tick_time
                advance(s,sup,bid,ask,now,bar,fresh,macro)
            # The cache changes only after a successful write, so failed writes are retried.
            # A newer tick alone is not worth re-sending the whole ledger; it stays in memory.
            if {**s,'last_tick':0}!={**CACHE,'last_tick':0}: request('PATCH',{'payload':s})
            CACHE=s
            STATUS=report(CACHE)
        except Exception as e: STATUS={'status':'Memory unavailable: '+type(e).__name__}
def status(): return dict(STATUS)

# Same lock and ledger as the feed writer; no separate database writer.
EDITABLE={'PAPER_RISK_PCT','PAPER_DAILY_LOSS_PCT','PAPER_MIN_LOT','PAPER_MAX_LOT','PAPER_RR'}
def update_risk(values):
    global CACHE,STATUS
    with LOCK:
        if CACHE is None: raise RuntimeError('Wait for connected memory')
        if os.getenv('PAPER_ENABLED')=='true' or CACHE.get('open'): raise RuntimeError('Disable paper and close open position first')
        if set(values)!=EDITABLE: raise ValueError('All five fields required')
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in values.values()): raise ValueError('Finite numbers required')
        s=copy.deepcopy(CACHE); s['risk_settings']=dict(values); c=config(s)
        if not 0<c['PAPER_RISK_PCT']<=10 or not 0<c['PAPER_DAILY_LOSS_PCT']<=20 or not 1<=c['PAPER_RR']<=5: raise ValueError('Outside demo bounds')
        step=c['PAPER_LOT_STEP']
        if not .01<=c['PAPER_MIN_LOT']<=c['PAPER_MAX_LOT']<=100 or any(abs(c[k]/step-round(c[k]/step))>1e-7 for k in ('PAPER_MIN_LOT','PAPER_MAX_LOT')): raise ValueError('Invalid lot bounds or step')
        if 'adaptive_policy' in s: validate(s['adaptive_policy'],c['PAPER_RISK_PCT'],c['PAPER_DAILY_LOSS_PCT'])
        audit=s.setdefault('risk_audit',[]); audit.append(dict(time=time.time(),before=config(CACHE),after=c)); s['risk_audit']=audit[-100:]
        request('PATCH',{'payload':s}); CACHE=s; STATUS=report(s)
        return STATUS

def reset_capital(amount):
    global CACHE,STATUS
    with LOCK:
        if CACHE is None: raise RuntimeError('Wait for connected memory')
        if os.getenv('PAPER_ENABLED')=='true' or CACHE.get('open'): raise RuntimeError('Disable paper and close open position first')
        if type(amount) not in (int,float) or not math.isfinite(amount) or not 1<=amount<=1000000 or round(amount,2)!=amount: raise ValueError('Capital must be USD 1–1000000, at most two decimals')
        old=copy.deepcopy(CACHE); s=initial(); s.update(initial_balance=amount,balance=amount,day_start=amount)
        for k in ('risk_settings','risk_audit','adaptive_policy','adaptive_audit','safety_paused','safety_audit'):
            if k in old: s[k]=old[k]
        archives=old.pop('capital_archives',[])
        archives.append(dict(archived_at=time.time(),ledger=old))
        s['capital_archives']=archives
        request('PATCH',{'payload':s}); CACHE=s; STATUS=report(s)
        return STATUS


def risk_review(s):
    c=config(s); base=c['PAPER_RISK_PCT']; p=s.get('adaptive_policy',dict(mode='manual',min_risk=min(.5,base),max_risk=base))
    return proposal(s,base,p)

def update_adaptive(values):
    global CACHE,STATUS
    with LOCK:
        if CACHE is None: raise RuntimeError('Wait for connected memory')
        if os.getenv('PAPER_ENABLED')=='true' or CACHE.get('open'): raise RuntimeError('Disable paper and close open position first')
        s=copy.deepcopy(CACHE); c=config(s); p=validate(values,c['PAPER_RISK_PCT'],c['PAPER_DAILY_LOSS_PCT'])
        audit=s.setdefault('adaptive_audit',[]); audit.append(dict(time=time.time(),before=s.get('adaptive_policy'),after=p)); s['adaptive_audit']=audit[-100:]; s['adaptive_policy']=p
        result=report(s); request('PATCH',{'payload':s}); CACHE=s; STATUS=result
        return result


def pause_execution():
    global CACHE,STATUS
    with LOCK:
        if CACHE is None: raise RuntimeError('Memory not initialized; disable PAPER_ENABLED in Render')
        s=copy.deepcopy(CACHE)
        s['safety_paused']=True
        s['safety_audit']=(s.get('safety_audit',[])+[dict(time=time.time(),action='pause')])[-100:]
        result=report(s)
        try: request('PATCH',{'payload':s})
        except Exception:
            CACHE=s; STATUS=result
            raise RuntimeError('Paused in this process only; disable PAPER_ENABLED in Render')
        CACHE=s; STATUS=result
        return {'paused':True}
