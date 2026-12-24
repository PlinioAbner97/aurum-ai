import os,time,requests,MetaTrader5 as mt5
url=os.environ['AURUM_URL'].rstrip('/')
token=os.environ['BRIDGE_TOKEN']
symbol=os.getenv('MT5_SYMBOL','XAUUSD')
if not mt5.initialize(): raise SystemExit(str(mt5.last_error()))
try:
    if not mt5.symbol_select(symbol,True): raise SystemExit('Symbol unavailable: '+symbol)
    while True:
        try:
            tick=mt5.symbol_info_tick(symbol)
            frames={}
            for name in ('M5','M15','H1','H4'):
                bars=mt5.copy_rates_from_pos(symbol,getattr(mt5,'TIMEFRAME_'+name),1,100)
                if bars is None: raise RuntimeError(str(mt5.last_error()))
                frames[name]=[{k:int(b[k]) if k=='time' else float(b[k]) for k in ('time','open','high','low','close')} for b in bars]
            if tick is None or time.time()-tick.time>90: raise RuntimeError('Quote unavailable or stale')
            r=requests.post(url+'/api/feed',headers={'X-Bridge-Token':token},json={'symbol':symbol,'bid':tick.bid,'ask':tick.ask,'frames':frames},timeout=20);r.raise_for_status();print('Feed sent',flush=True)
        except Exception as e: print('Feed error:',e,flush=True)
        time.sleep(15)
finally: mt5.shutdown()
