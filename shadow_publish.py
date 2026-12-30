"""SQLite telemetry that only queries; never connects to MT5 or sends orders."""
import os,time,json,sqlite3,argparse
from pathlib import Path
from urllib.request import Request,urlopen

def snapshot(path,scenario):
    p=Path(path).resolve(); observed=0; heartbeat=None
    with sqlite3.connect(p.as_uri()+'?mode=rw',uri=True,timeout=30) as db:
        # rw lets SQLite recover an interrupted write; query_only blocks SQL writes.
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN'); config=json.loads(db.execute('select value from config where id=1').fetchone()[0]); books=[]
        for mode,raw in db.execute('select mode,state from books'):
            s=json.loads(raw); counts={}; wins=0; gross=loss=0.; reasons={}
            for kind,data in db.execute('select kind,data from events where mode=?',(mode,)):
                counts[kind]=counts.get(kind,0)+1; e=json.loads(data)
                if kind=='close':
                    pnl=e['pnl']; wins+=pnl>0; gross+=max(0,pnl); loss+=max(0,-pnl)
                if kind=='reject': reasons[e['reason']]=reasons.get(e['reason'],0)+1
            books.append(dict(mode=mode,balance=s['balance'],equity=s.get('equity',s['balance']),dd=s['dd'],closed=s['closed'],position=s['pos'],wins=wins,pf=gross/loss if loss else None,rejections=reasons))
        if db.execute("select 1 from sqlite_master where type='table' and name='heartbeat'").fetchone():
            row=db.execute('select value from heartbeat where id=1').fetchone()
            if row: heartbeat=json.loads(row[0]); observed=heartbeat['observed']
        return dict(scenario=scenario,observed=observed,heartbeat=heartbeat,capital=config[1],risk=config[2],minimum=config[3],books=books)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--once',action='store_true'); a=p.parse_args()
    url=os.environ['AURUM_URL'].rstrip('/')+'/api/shadow'; token=os.environ['BRIDGE_TOKEN']
    if not url.startswith('https://'): raise ValueError('HTTPS required')
    while True:
        for scenario in ('500','5000'):
            try:
                data=snapshot('shadow_'+scenario+'.sqlite',scenario)
                with urlopen(Request(url,data=json.dumps(data,allow_nan=False).encode(),headers={'Content-Type':'application/json','X-Bridge-Token':token},method='POST'),timeout=15) as r: print(scenario,r.status,len(data['books']),flush=True)
            except Exception as e: print(scenario,type(e).__name__,str(e),flush=True)
        if a.once: break
        time.sleep(30)
if __name__=='__main__': main()
