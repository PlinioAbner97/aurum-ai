import os,secrets,time,threading,json,math
from fastapi import APIRouter,Header,HTTPException,Request
router=APIRouter(); lock=threading.Lock(); latest={}
@router.post('/api/shadow')
async def ingest(request:Request,x_bridge_token:str=Header(default='')):
    token=os.getenv('BRIDGE_TOKEN','')
    if not token or not secrets.compare_digest(token,x_bridge_token): raise HTTPException(401,'Invalid token')
    raw=await request.body()
    if len(raw)>100000: raise HTTPException(413,'Too large')
    try:
        data=json.loads(raw); books=data['books']; stamp=float(data['observed'])
        assert data['scenario'] in ('500','5000') and len(books)<=4 and math.isfinite(stamp)
        assert all(b['mode'] in ('current','candidate','h4_solo','h4_confirm') for b in books)
        json.dumps(data,allow_nan=False)
    except (ValueError,KeyError,TypeError,AssertionError): raise HTTPException(422,'Invalid snapshot')
    with lock: latest[data['scenario']]=dict(data,received=time.time())
    return {'ok':True}
@router.get('/api/shadow')
def read():
    with lock: return {'scenarios':list(latest.values()),'now':time.time()}
