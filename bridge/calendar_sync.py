"""Independent calendar sync; failures never stop the market feed."""
import os
import time
from pathlib import Path
import requests
URL='https://www.bls.gov/schedule/news_release/bls.ics'
# Fallback: the calendar downloaded by hand in a browser and saved next to this script.
LOCAL=Path(__file__).with_name('bls.ics')
LOCAL_MAX_AGE=7*86400
DOWNLOAD_EVERY=6*3600
LIMIT=2_000_000
CACHE={'raw':None,'next':0.0}

def download():
    contact=os.getenv('BLS_CONTACT_EMAIL','').strip()
    agent='AurumResearch/0.6.3.3'+(f' ({contact})' if contact else '')
    with requests.get(URL,timeout=(8,20),stream=True,headers={'User-Agent':agent}) as r:
        r.raise_for_status()
        raw=bytearray()
        for chunk in r.iter_content(65536):
            raw.extend(chunk)
            if len(raw)>LIMIT: raise ValueError('Calendar too large')
    return bytes(raw)

def calendar():
    # BLS limits automated access, so a failed download is not retried for hours.
    if time.time()>=CACHE['next']:
        CACHE['next']=time.time()+DOWNLOAD_EVERY
        try: CACHE['raw']=download()
        except Exception as exc:
            CACHE['raw']=None
            print(f'Calendar BLS download failed | {type(exc).__name__}: {exc}',flush=True)
    if CACHE['raw']: return CACHE['raw'],'download'
    if not LOCAL.exists(): raise RuntimeError(f'No calendar: save bls.ics in {LOCAL.parent}')
    if time.time()-LOCAL.stat().st_mtime>LOCAL_MAX_AGE: raise RuntimeError('bls.ics is older than 7 days; download it again')
    if LOCAL.stat().st_size>LIMIT: raise ValueError('Calendar too large')
    return LOCAL.read_bytes(),'local file'

def sync_once(url,token):
    raw,source=calendar()
    r=requests.post(url+'/api/calendar/bls',data=raw,headers={'X-Bridge-Token':token,'Content-Type':'text/calendar'},timeout=20)
    r.raise_for_status()
    return r.json()['events'],source

def sync_loop(url,token):
    while True:
        try:
            events,source=sync_once(url,token)
            print(f'Calendar BLS synced | events={events} | source={source}',flush=True)
            time.sleep(900)
        except Exception as exc:
            print(f'Calendar BLS error | {type(exc).__name__}: {exc}',flush=True)
            time.sleep(300)
