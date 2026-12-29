"""Background macro observations; never places orders or infers sentiment from headlines."""
import os, time, json, threading, math
from datetime import datetime, timezone
from urllib.request import urlopen, Request
from urllib.parse import urlencode
import xml.etree.ElementTree as ET
from pathlib import Path
from calendar_auto import parse, URL
LOCK=threading.Lock()
STATE={}
BRIDGE={}
SERIES={'Dollar index (broad, not DXY)':'DTWEXBGS','US 10-year real yield':'DFII10','Fed policy upper bound':'DFEDTARU','CPI':'CPIAUCSL','Payrolls':'PAYEMS','PCE price index':'PCEPI'}
def fetch(url):
    with urlopen(Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; AurumResearch/0.6.3.1)'}),timeout=8) as r:
        return r.read(2_000_000)
def refresh():
    key=os.getenv('FRED_API_KEY',''); out={}
    for name,sid in SERIES.items():
        if not key: out[name]={'status':'Not configured'}; continue
        try:
            q=urlencode(dict(series_id=sid,api_key=key,file_type='json',sort_order='desc',limit=15))
            rows=json.loads(fetch('https://api.stlouisfed.org/fred/series/observations?'+q))['observations']
            vals=[(r['date'],float(r['value'])) for r in rows if r['value']!='.' and math.isfinite(float(r['value']))]
            d,v=vals[0]; out[name]=dict(status='OK',date=d,value=v,change=round(v-vals[1][1],4) if len(vals)>1 else None)
        except Exception: out[name]={'status':'Unavailable'}
    try:
        root=ET.fromstring(fetch('https://www.federalreserve.gov/feeds/press_all.xml'))
        news=[dict(title=i.findtext('title',''),date=i.findtext('pubDate','')) for i in root.findall('.//item')[:8]]
        news_status='OK' if news else 'Unavailable'
    except Exception: news=[]; news_status='Unavailable'
    try: bls=parse(fetch(URL)); bls_status='OK'; bls_error=None
    except Exception as exc: bls=[]; bls_status='Unavailable'; bls_error=f'{type(exc).__name__}: {exc}'[:300]
    with LOCK: STATE.update(bls=bls,bls_status=bls_status,bls_error=bls_error,updated=time.time(),series=out,news=news,news_status=news_status)
def ingest_bridge_calendar(raw):
    # Parse on server, never trust a client-supplied verification flag.
    events=parse(raw)
    with LOCK: BRIDGE.update(events=events,received=time.time())
    return len(events)

def worker():
    while True:
        refresh(); time.sleep(900)
def snapshot(now=None):
    now=time.time() if now is None else now
    with LOCK: s=dict(STATE); bridge=dict(BRIDGE)
    s['fresh']=0<=now-s.get('updated',0)<=1800
    s['calendar_status']='Unverified'; s['events']=[]; s['blocked']=True; s['reason']='Economic calendar not verified'
    try:
        raw=json.loads(Path(__file__).with_name('macro_calendar.json').read_text())
        def stamp(x):
            d=datetime.fromisoformat(x.replace('Z','+00:00'))
            if d.tzinfo is None: raise ValueError('Timezone required')
            return d.timestamp()
        start,end=stamp(raw['verified_from']),stamp(raw['verified_until'])
        events=[dict(name=e['name'],time=e['time'],ts=stamp(e['time'])) for e in raw['events']]
        s['events']=[e for e in events if now-1800<=e['ts']<=now+86400]
        if start<=now-1800 and now+3600<=end and end-start<=7*86400 and raw.get('source'):
            s['calendar_status']='Manually verified'; s['blocked']=False; s['reason']='No scheduled event in guard window'
            if any(-1800<=e['ts']-now<=3600 for e in events): s['blocked']=True; s['reason']='Scheduled high-impact event guard'
    except Exception: pass
    auto=s.get('bls',[]) if s['fresh'] and s.get('bls_status')=='OK' else []
    s['bls_source']='Render' if auto else None
    s['bls_bridge_age_seconds']=round(now-bridge['received'],1) if bridge else None
    if not auto and bridge and 0<=now-bridge['received']<=1800:
        auto=bridge['events']
        s.update(bls=auto,bls_status='OK',bls_source='Windows bridge')
    # BLS alone does not verify BEA/FOMC coverage; keep existing fail-closed gate.
    s['events']+= [e for e in auto if now-1800<=e['ts']<=now+86400]
    if any(-1800<=e['ts']-now<=3600 for e in auto): s.update(blocked=True,reason='BLS scheduled event guard')
    return s
def gate(sup, macro):
    sup['technical_decision']=sup['decision']
    if sup['decision'] in ('BUY','SELL') and macro['blocked']:
        sup.update(decision='WAIT',setup=None,reason=macro['reason'])
    return sup
