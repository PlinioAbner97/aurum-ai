import numpy as np

def evaluate(bars):
    c,h,l,o=[np.array([getattr(b,k) for b in bars],dtype=float) for k in ('close','high','low','open')]
    atr=float(np.mean(np.maximum(h[1:]-l[1:],np.maximum(abs(h[1:]-c[:-1]),abs(l[1:]-c[:-1])))[-14:]))
    ph=[i for i in range(2,len(c)-2) if h[i]>max(h[i-2:i]) and h[i]>max(h[i+1:i+3])]
    pl=[i for i in range(2,len(c)-2) if l[i]<min(l[i-2:i]) and l[i]<min(l[i+1:i+3])]
    structure='NEUTRAL'
    if len(ph)>=2 and len(pl)>=2:
        if h[ph[-1]]>h[ph[-2]] and l[pl[-1]]>l[pl[-2]]: structure='BUY'
        elif h[ph[-1]]<h[ph[-2]] and l[pl[-1]]<l[pl[-2]]: structure='SELL'
    bos='BUY' if ph and c[-2]<=h[ph[-1]]<c[-1] else 'SELL' if pl and c[-2]>=l[pl[-1]]>c[-1] else 'NEUTRAL'
    event='CHoCH candidate' if bos!='NEUTRAL' and structure not in ('NEUTRAL',bos) else 'BOS candidate'
    fvg='BUY' if l[-1]>h[-3] else 'SELL' if h[-1]<l[-3] else 'NEUTRAL'
    ob='NEUTRAL'; detail='No displacement-confirmed candidate'
    if atr>0 and abs(c[-1]-o[-1])>=atr and bos!='NEUTRAL':
        for i in range(len(c)-2,max(-1,len(c)-7),-1):
            if (bos=='BUY' and c[i]<o[i]) or (bos=='SELL' and c[i]>o[i]):
                ob=bos; detail=f'Candidate zone {l[i]:.2f}–{h[i]:.2f}'; break
    regime='TREND' if abs(c[-20:].mean()-c[-50:].mean())>atr and atr>0 else 'RANGE / UNCLEAR'
    return [('Structure',structure,'Confirmed two-bar swing pivots'),('BOS / CHoCH',bos,event if bos!='NEUTRAL' else 'No new break'),('FVG',fvg,'Latest three closed candles'),('Order block',ob,detail),('Regime','NEUTRAL',regime)],atr
