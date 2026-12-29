"""Conservative BLS iCalendar ingestion. Other releases require verified manual coverage."""
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
import re
URL='https://www.bls.gov/schedule/news_release/bls.ics'
def parse(raw):
    text=re.sub(r'\n[ \t]','',raw.decode('utf-8-sig').replace('\r\n','\n').replace('\r','\n'))
    if 'BEGIN:VCALENDAR' not in text: raise ValueError('Not iCalendar')
    events=[]
    for block in text.split('BEGIN:VEVENT')[1:]:
        block=block.split('END:VEVENT')[0]; title=re.search(r'^SUMMARY[^:]*:(.+)$',block,re.M); dt=re.search(r'^DTSTART([^:]*):([^\r\n]+)',block,re.M)
        if not title or not dt: raise ValueError('Incomplete event')
        name=title[1].strip(); params,value=dt.groups()
        if not re.search(r'consumer price|employment situation|producer price|job openings|employment cost',name,re.I): continue
        if 'RRULE' in block: raise ValueError('Recurring release unsupported')
        if value.endswith('Z'): d=datetime.strptime(value,'%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
        else:
            tz=re.search(r'TZID=([^;]+)',params)
            if not tz: raise ValueError('Missing timezone')
            d=datetime.strptime(value,'%Y%m%dT%H%M%S').replace(tzinfo=ZoneInfo({'Eastern Standard Time':'America/New_York','US/Eastern':'America/New_York'}.get(tz[1],tz[1])))
        events.append(dict(name=name,time=d.astimezone(timezone.utc).isoformat(),ts=d.timestamp()))
    if not events: raise ValueError('No recognized releases')
    return events
