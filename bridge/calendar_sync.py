"""Independent calendar sync; failures never stop the market feed."""
import time
import requests
URL='https://www.bls.gov/schedule/news_release/bls.ics'
def sync_once(url,token):
    with requests.get(URL,timeout=(8,20),stream=True,headers={'User-Agent':'AurumResearch/0.6.3.2'}) as r:
        r.raise_for_status()
        raw=bytearray()
        for chunk in r.iter_content(65536):
            raw.extend(chunk)
            if len(raw)>2_000_000: raise ValueError('Calendar too large')
    r=requests.post(url+'/api/calendar/bls',data=bytes(raw),headers={'X-Bridge-Token':token,'Content-Type':'text/calendar'},timeout=20)
    r.raise_for_status()
    return r.json()['events']
def sync_loop(url,token):
    while True:
        try:
            print(f'Calendar BLS synced | events={sync_once(url,token)}',flush=True)
            time.sleep(900)
        except Exception as exc:
            print(f'Calendar BLS error | {type(exc).__name__}: {exc}',flush=True)
            time.sleep(300)
