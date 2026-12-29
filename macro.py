"""Background macro observations; never places orders or infers sentiment from headlines."""
import os, time, json, threading, math
from datetime import datetime, timezone
from urllib.request import urlopen, Request
from urllib.parse import urlencode
import xml.etree.ElementTree as ET
from pathlib import Path
LOCK=threading.Lock()
STATE={}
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
    with LOCK: STATE.update(updated=time.time(),series=out,news=news,news_status=news_status)
def worker():
    while True:
        refresh(); time.sleep(900)
def snapshot(now=None):
    now=time.time() if now is None else now
    with LOCK: s=dict(STATE)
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
    # The published schedule counts as calendar verification while it covers the whole guard window.
    # It cannot know about rescheduled or unscheduled events; manual entries still apply.
    try:
        raw=json.loads(Path(__file__).with_name('release_schedule.json').read_text())
        def utc(x): return datetime.fromisoformat(x.replace('Z','+00:00')).timestamp()
        auto=[dict(name=e['name'],time=e['time'],ts=utc(e['time'])) for e in raw['events']]
        start,end=utc(raw['checked']+'T00:00:00Z'),utc(raw['valid_until'])
        s['schedule_status']='OK' if now+3600<=end else 'Expired'
        if s['schedule_status']=='OK' and start<=now and auto and s['calendar_status']!='Manually verified':
            s.update(calendar_status='Published schedule',blocked=False,reason='No scheduled event in guard window')
    except Exception: auto=[]; s['schedule_status']='Unavailable'
    s['events']+=[e for e in auto if now-1800<=e['ts']<=now+86400]
    if any(-1800<=e['ts']-now<=3600 for e in auto): s.update(blocked=True,reason='Published release schedule guard')
    return s
def gate(sup, macro):
    sup['technical_decision']=sup['decision']
    if sup['decision'] in ('BUY','SELL') and macro['blocked']:
        sup.update(decision='WAIT',setup=None,reason=macro['reason'])
    return sup
