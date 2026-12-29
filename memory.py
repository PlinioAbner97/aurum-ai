"""Single-worker paper research ledger, persisted atomically as one JSON document."""
import os,json,time,threading,math,copy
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
def advance(s,sup,bid,ask,now,bar,fresh,macro):
    day=datetime.fromtimestamp(now,timezone.utc).date().isoformat()
    if s['day']!=day: s.update(day=day,day_start=s['balance'])
    if not fresh: return s
    t=s['open']
    if t:
        price=bid if t['side']=='BUY' else ask
        sign=1 if t['side']=='BUY' else -1
        if sign*(price-t['sl'])<=0 or sign*(price-t['tp'])>=0:
            pnl=round(sign*(price-t['entry'])*t['units'],4)
            t.update(exit=price,closed=now,pnl=pnl,r=pnl/t['risk'])
            s['balance']=round(s['balance']+pnl,4); s['trades'].append(t); s['open']=None
    side=sup['decision']; setup=sup.get('setup'); sig=side+'|'+sup['reason']
    if bar!=s['last_bar'] or sig!=s['last_signal']:
        s['decisions'].append(dict(time=now,decision=side,reason=sup['reason'],agents=sup['agents'],bid=bid,ask=ask,macro=macro.get('calendar_status')))
        s['decisions']=s['decisions'][-500:]
    new=bar!=s['last_bar'] or sig!=s['last_signal']
    s.update(last_bar=bar,last_signal=sig)
    if new and not t and not s['open'] and side in ('BUY','SELL') and setup and not macro.get('blocked',True):
        # Explicit broker assumptions; disabled until user verifies specifications.
        if os.getenv('PAPER_ENABLED')!='true': return s
        contract=float(os.environ['PAPER_CONTRACT_SIZE']); step=float(os.environ['PAPER_LOT_STEP']); minimum=float(os.environ['PAPER_MIN_LOT'])
        if not all(math.isfinite(x) and x>0 for x in (contract,step,minimum)): return s
        entry=ask if side=='BUY' else bid; dist=abs(entry-setup['sl']); budget=min(s['balance']*.05,s['balance']-s['day_start']*.90)
        if dist<=0 or budget<=0 or (side=='BUY' and not setup['sl']<entry<setup['tp']) or (side=='SELL' and not setup['tp']<entry<setup['sl']): return s
        lots=round(min(100.,math.floor(budget/(dist*contract*step)+1e-10)*step),8)
        if lots+1e-12>=minimum:
            s['open']=dict(side=side,entry=entry,sl=setup['sl'],tp=setup['tp'],units=lots*contract,lots=lots,risk=dist*lots*contract,opened=now,agents=[a['timeframe']+' '+a['name'] for a in sup['agents'] if a['eligible'] and a['vote']==side])
    return s
def report(s):
    trades=s['trades']; peak=s.get('initial_balance',50.); equity=peak; dd=0.; agents={}
    for t in trades:
        equity+=t['pnl']; peak=max(peak,equity); dd=max(dd,peak-equity)
        for a in t['agents']:
            x=agents.setdefault(a,dict(trades=0,pnl=0.,wins=0)); x['trades']+=1; x['pnl']+=t['pnl']; x['wins']+=int(t['pnl']>0)
    return dict(status='Connected',risk_per_trade_pct=5,daily_loss_limit_pct=10,initial_balance=s.get('initial_balance',50.),balance=s['balance'],closed=len(trades),wins=sum(t['pnl']>0 for t in trades),drawdown=round(dd,4),open=s['open'],decisions=len(s['decisions']),recent=s['decisions'][-10:],agents=agents,paper_enabled=os.getenv('PAPER_ENABLED')=='true',learning='Collecting observational results; no automatic weight changes')
def record(sup,bid,ask,now,bar,fresh,macro):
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
            advance(s,sup,bid,ask,now,bar,fresh,macro)
            # The cache changes only after a successful write, so failed writes are retried.
            if s!=CACHE: request('PATCH',{'payload':s}); CACHE=s
            STATUS=report(CACHE)
        except Exception as e: STATUS={'status':'Memory unavailable: '+type(e).__name__}
def status(): return dict(STATUS)
