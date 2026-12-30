"""AURUM v0.9.5 local read-only forward research. Never sends orders."""
import argparse, json, math, sqlite3, time
from datetime import datetime, timezone
from types import SimpleNamespace

MODES=('current','candidate','h4_solo','h4_confirm')

def step(db, mode, setup, key, bid, ask, now, capital, risk, minimum, slip=.05, commission=7):
    row=db.execute('select state from books where mode=?',(mode,)).fetchone()
    s=json.loads(row[0]) if row else dict(balance=capital,peak=capital,dd=0,day='',day_start=capital,pos=None,last=None,closed=0)
    day=datetime.fromtimestamp(now,timezone.utc).date().isoformat()
    if s['day']!=day: s.update(day=day,day_start=s['balance'])
    events=[]; p=s['pos']; had=bool(p)
    if p:
        sign=p['sign']; quote=bid if sign==1 else ask
        reason='stop' if sign*(quote-p['sl'])<=0 else 'target' if sign*(quote-p['tp'])>=0 else None
        pnl=(sign*(quote-sign*slip-p['entry'])*100-commission)*p['lots']
        if reason:
            s['balance']+=pnl; s['closed']+=1; s['pos']=None
            events.append(('close',dict(**p,pnl=pnl,reason=reason,exit=quote-sign*slip)))
    if setup and key!=s['last']:
        s['last']=key
        if had: events.append(('reject',{'reason':'position_open'}))
        else:
            sign=1 if setup['side']=='BUY' else -1; entry=(ask if sign==1 else bid)+sign*slip; stop=setup['sl']; dist=sign*(entry-stop)
            per=(dist+slip)*100+commission; budget=s['balance']*risk/100; daily=s['balance']-.9*s['day_start']; margin=entry
            required=per*minimum/(risk/100) if per>0 else None
            reason='invalid_stop' if dist<=0 else 'daily_limit' if daily<=0 else 'risk_budget' if budget<per*minimum else 'daily_remaining' if daily<per*minimum else 'margin' if s['balance']<(margin+per)*minimum else None
            if reason: events.append(('reject',dict(reason=reason,minimum_capital=required,stop_distance=dist)))
            else:
                lots=math.floor(min(100,budget/per,daily/per,s['balance']/(margin+per))/.01+1e-9)*.01
                if lots<minimum-1e-9: events.append(('reject',{'reason':'lot_rounding'}))
                else:
                    p=dict(sign=sign,entry=entry,sl=stop,tp=entry+sign*(2*per/100+slip+commission/100),lots=lots,risk=per*lots,time=now)
                    s['pos']=p; events.append(('open',p))
    p=s['pos']; equity=s['balance']
    if p: equity+=(p['sign']*((bid if p['sign']==1 else ask)-p['sign']*slip-p['entry'])*100-commission)*p['lots']
    s['peak']=max(s['peak'],equity); s['dd']=max(s['dd'],1-equity/s['peak']); s['equity']=equity
    for kind,data in events: db.execute('insert into events values(?,?,?,?)',(now,mode,kind,json.dumps(data)))
    db.execute('insert or replace into books values(?,?)',(mode,json.dumps(s)))
    return events

def init(db):
    db.execute('create table if not exists heartbeat(id integer primary key,value text)')
    db.execute('create table if not exists books(mode text primary key,state text)'); db.execute('create table if not exists events(time real,mode text,kind text,data text)'); db.execute('create table if not exists config(id integer primary key,value text)')

def main():
    p=argparse.ArgumentParser(); p.add_argument('--capital',type=float,default=500); p.add_argument('--risk',type=float,default=1); p.add_argument('--min-lot',type=float,choices=[.01,.02],default=.01); p.add_argument('--db',default='shadow_v095.sqlite'); p.add_argument('--symbol',default='XAUUSD'); p.add_argument('--offset',type=int,default=2); p.add_argument('--once',action='store_true'); p.add_argument('--report',action='store_true'); a=p.parse_args()
    if not (math.isfinite(a.capital) and a.capital>0 and .1<=a.risk<=2): p.error('Capital positive; risk 0.1–2 percent')
    db=sqlite3.connect(a.db); init(db)
    if a.report:
        for mode,state in db.execute('select * from books'): print(mode,json.loads(state))
        for row in db.execute('select mode,kind,count(*) from events group by mode,kind'): print(*row)
        return
    config=json.dumps([a.symbol,a.capital,a.risk,a.min_lot,a.offset]); old=db.execute('select value from config where id=1').fetchone()
    if old and old[0]!=config: raise RuntimeError('Use a new --db for changed settings')
    db.execute('insert or ignore into config values(1,?)',(config,)); db.commit()
    import MetaTrader5 as mt5
    from portfolio_backtest import candidate, SECONDS
    from adaptive_quantitative import h4_setup
    from backtest import signals
    from analytics import evaluate
    from supervisor import decide
    if not mt5.initialize(): raise RuntimeError(mt5.last_error())
    try:
        if not mt5.symbol_select(a.symbol,True): raise RuntimeError('Symbol unavailable')
        info=mt5.symbol_info(a.symbol)
        if info.trade_contract_size!=100 or abs(info.volume_step-.01)>1e-8: raise RuntimeError('Unsupported contract specifications')
        print('SHADOW ONLY — no orders. Ctrl+C to stop.',flush=True)
        started=time.time(); observed=0
        while True:
            tick=mt5.symbol_info_tick(a.symbol); now=time.time(); frames={}; keys={}
            if tick and 0<tick.bid<=tick.ask and -5<=now-(tick.time-a.offset*3600)<=90:
                for tf,sec in SECONDS.items():
                    rates=mt5.copy_rates_from_pos(a.symbol,getattr(mt5,'TIMEFRAME_'+tf),1,60)
                    if rates is None or len(rates)!=60: break
                    bars=[SimpleNamespace(**{k:float(x[k]) for k in ('open','high','low','close','spread')},time=int(x['time'])) for x in rates]
                    close=bars[-1].time+sec-a.offset*3600
                    if not -5<=now-close<=2*sec: break
                    votes,atr=signals(bars); extra,_=evaluate(bars); frames[tf]=dict(votes=votes,atr=atr,regime=next(d for n,v,d in extra if n=='Regime')); keys[tf]=close
                setups=[None]*4
                if len(frames)==4:
                    setups=[decide(frames,tick.bid,tick.ask,True,now)['setup'],candidate(frames,tick.bid,tick.ask,now),h4_setup(frames['H4'],tick.bid,tick.ask,False),h4_setup(frames['H4'],tick.bid,tick.ask,True)]
                with db:
                    for i,mode in enumerate(MODES):
                        setup=setups[i]; key=json.dumps([list(keys.values()) if i==0 else [keys.get('H4'),keys.get('H1')] if i==1 else keys.get('H4'),setup['side'] if setup else None])
                        for event in step(db,mode,setup,key,tick.bid,tick.ask,now,a.capital,a.risk,a.min_lot): print(mode,event,flush=True)
                    if len(frames)==4: observed=now
                    db.execute('insert or replace into heartbeat values(1,?)',(json.dumps(dict(checked=now,observed=observed,started=started,status='online' if len(frames)==4 else 'partial',frames=len(frames),signals=[x['side'] if x else 'WAIT' for x in setups] if len(frames)==4 else [],tick_age=now-(tick.time-a.offset*3600))),))
                print(datetime.now(timezone.utc).isoformat(), 'frames',len(frames),'signals',[x['side'] if x else 'WAIT' for x in setups],flush=True)
            else:
                with db:
                    db.execute('insert or replace into heartbeat values(1,?)',(json.dumps(dict(checked=now,observed=observed,started=started,status='stale',frames=0,signals=[])),))
                print('WAIT: stale or invalid tick',flush=True)
            if a.once: break
            time.sleep(15)
    finally: mt5.shutdown(); db.close()

if __name__=='__main__': main()
