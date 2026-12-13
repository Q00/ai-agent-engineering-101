from pathlib import Path
from datetime import datetime, timezone, timedelta
import json,re
CASES=(('13:06','박병우-277c'),('13:12','임명숙-a96b'),('13:24','이준영-a51d'),('13:38','황동준-65ea'),('14:21','김민영-7a21'),('14:59','이윤수-97d1'),('16:43','서재학-f3ca'),('17:07','윤태희-c1a2'))
KST=timezone(timedelta(hours=9))
TOKEN=re.compile(r'[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{12,}|(?<![A-Za-z0-9])[A-Za-z0-9_+/=-]{48,}(?![A-Za-z0-9])')
def clean(s,name):
 return TOKEN.sub('[가림]',s).replace(name,'[손님]')[:480]
def load(path):
 p=Path(path);rows=[];bad=0;cap=8*1024*1024
 if p.resolve()!=Path.cwd()/p or not p.is_file():return rows,{'available':False}
 with p.open('rb') as f:
  cut=f.seek(0,2)>cap;f.seek(-cap,2) if cut else f.seek(0)
  if cut:f.readline()
  for line in f.read(cap).splitlines():
   try:
    v=json.loads(line)
    if not isinstance(v,dict):raise ValueError()
    rows.append(v)
   except (ValueError,UnicodeError):bad+=1
 return rows,{'available':True,'tail_only':cut,'malformed':bad}
def select(talk, issued, at, name, offset):
 selected=[];signals=[]
 for x in talk:
  t=x.get('ts')
  if x.get('from')!=name or type(t) not in (int,float) or not at-1800<=t<at+960:continue
  if all(isinstance(x.get(k),str) for k in ('text','reply')):selected.append({'at':int(t),'text':clean(x['text'],name),'reply':clean(x['reply'],name)})
 for x in issued:
  t=x.get('at');s=x.get('sku')
  if type(t) is int and at-1800<=t<at+960 and isinstance(s,str) and re.fullmatch(r'G[0-9a-f]{8}',s,re.I):signals.append({'at':t,'sku':s})
 selected.sort(key=lambda x:x['at']);signals.sort(key=lambda x:x['at']);next_offset=offset+3
 return {'turns':selected[offset:next_offset],'turn_count':len(selected),'next_offset':next_offset if next_offset<len(selected) else None,'nearby_unlinked_issue_signals':[z for z in signals if at-120<=z['at']<at+180][:10],'settlement_verified':False}
def run(a,k):
 i=a.get('case');o=a.get('offset',0)
 if set(a)-{'case','offset'} or type(i) is not int or not 1<=i<=8 or type(o) is not int or o<0:raise ValueError('invalid args')
 when,n=CASES[i-1];t=int(datetime.fromisoformat('2026-11-28T'+when).replace(tzinfo=KST).timestamp());r,rm=load('logs/talk.jsonl');c,cm=load('data/checkouts.jsonl')
 return {'case':i,'time_kst':when,'coverage':{'talk':rm,'issued':cm},**select(r,c,t,n,o)}
