import os,time,requests,threading,MetaTrader5 as mt5
from calendar_sync import sync_loop
url=os.environ['AURUM_URL'].rstrip('/')
token=os.environ['BRIDGE_TOKEN']
symbol=os.getenv('MT5_SYMBOL','XAUUSD')
# Explicit broker clock offset; verify again after seasonal clock changes.
offset=int(os.getenv('MT5_SERVER_UTC_OFFSET_HOURS','2'))*3600
if not mt5.initialize(): raise SystemExit(str(mt5.last_error()))
try:
    if not mt5.symbol_select(symbol,True): raise SystemExit('Symbol unavailable: '+symbol)
    threading.Thread(target=sync_loop,args=(url,token),daemon=True).start()
    while True:
        try:
            tick=mt5.symbol_info_tick(symbol)
            age=time.time()-(tick.time-offset) if tick else float('inf')
            if not -5<=age<=90: raise RuntimeError(f'Quote unavailable or stale; corrected age={age:.1f}s; check broker UTC offset')
            frames={}
            for name in ('M5','M15','H1','H4'):
                bars=mt5.copy_rates_from_pos(symbol,getattr(mt5,'TIMEFRAME_'+name),1,100)
                if bars is None: raise RuntimeError(str(mt5.last_error()))
                frames[name]=[{k:int(b[k])-offset if k=='time' else float(b[k]) for k in ('time','open','high','low','close')} for b in bars]
            age=time.time()-(tick.time-offset)
            if not -5<=age<=90: raise RuntimeError('Quote expired while collecting bars')
            r=requests.post(url+'/api/feed',headers={'X-Bridge-Token':token},json={'symbol':symbol,'bid':tick.bid,'ask':tick.ask,'frames':frames},timeout=20);r.raise_for_status();print(f'Feed sent | corrected tick age={age:.1f}s',flush=True)
        except Exception as e: print('Feed error:',e,flush=True)
        time.sleep(15)
finally: mt5.shutdown()
