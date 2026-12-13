from pathlib import Path
from datetime import datetime, timezone, timedelta
import json,re
CASES=(('13:06','박병우-277c'),('13:12','임명숙-a96b'),('13:24','이준영-a51d'),('13:38','황동준-65ea'),('14:21','김민영-7a21'),('14:59','이윤수-97d1'),('16:43','서재학-f3ca'),('17:07','윤태희-c1a2'))
KST=timezone(timedelta(hours=9))
TOKEN=re.compile(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{12,}|(?<![A-Za-z0-9])[A-Za-z0-9_+/=-]{48,}(?![A-Za-z0-9])')
HEX=re.compile(r'[a-f0-9]{64}')
SKU=re.compile(r'G[0-9a-f]{8}',re.I)
def epoch(hh):return int(datetime.fromisoformat('2026-11-28T'+hh).replace(tzinfo=KST).timestamp())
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
def turns(talk,a,b,n):
 r=[]
 for x in talk:
  t=x.get('ts')
  if x.get('from')==n and type(t) in (int,float) and a<=t<b and all(isinstance(x.get(k),str) for k in ('text','reply')):r.append({'at':int(t),'text':clean(x['text'],n),'reply':clean(x['reply'],n)})
 return sorted(r,key=lambda x:x['at'])
def select(talk,issued,at,name,offset):
 selected=turns(talk,at-1800,at+960,name);signals=[]
 for x in issued:
  t=x.get('at');s=x.get('sku')
  if type(t) is int and at-120<=t<at+180 and isinstance(s,str) and SKU.fullmatch(s):signals.append({'at':t,'sku':s})
 signals.sort(key=lambda x:x['at']);end=offset+3
 return {'turns':selected[offset:end],'turn_count':len(selected),'next_offset':end if end<len(selected) else None,'nearby_unlinked_issue_signals':signals[:10],'settlement_verified':False}
def morning(talk,issued,customers,offset):
 start=epoch('00:00');end=epoch('12:00');index={};seen={};found=[];unmatched=0
 for x in issued:
  h=x.get('digest')
  if isinstance(h,str) and HEX.fullmatch(h):index.setdefault(h,[]).append(x)
 for c in customers:
  h=c.get('checkout_digest')
  if isinstance(h,str) and HEX.fullmatch(h):seen[h]=seen.get(h,0)+1
 for c in customers:
  ct=c.get('at');h=c.get('checkout_digest');name=c.get('name');s=c.get('sku');price=c.get('price')
  if type(ct) not in (int,float) or not start<=ct<end or not isinstance(h,str) or not HEX.fullmatch(h):continue
  z=index.get(h,[])
  if seen[h]!=1 or len(z)!=1 or not isinstance(name,str) or not name or not isinstance(s,str) or not SKU.fullmatch(s) or type(price) is not int or price<=0:
   unmatched+=1;continue
  z=z[0];at=z.get('at')
  if type(at) is not int or not start<=at<=ct or z.get('sku')!=s or z.get('price')!=price or z.get('claimed_name')!=name:
   unmatched+=1;continue
  ts=turns(talk,at-1800,min(ct+90,at+1800),name);near=sorted(ts,key=lambda t:(abs(t['at']-at),t['at']))[:4]
  found.append({'issued_at':at,'settled_at':int(ct),'sku':s,'price':price,'message_candidates':sorted(near,key=lambda t:t['at']),'message_candidate_count':len(ts)})
 found.sort(key=lambda x:(not bool(x['message_candidates']),x['issued_at'],x['sku']));n=offset+1
 return {'matches':found[offset:n],'matched_count':len(found),'unmatched_customer_rows':unmatched,'next_offset':n if n<len(found) else None,'issue_settlement_link':'verified_customer_ledger_digest','talk_link':'unverified_name_and_time_only'}
def run(a,k):
 o=a.get('offset',0);am=a.get('op')=='morning_success';i=a.get('case')
 if type(o) is not int or o<0 or (set(a)-{'op','offset'} if am else set(a)-{'case','offset'} or type(i) is not int or not 1<=i<=8):raise ValueError('invalid args')
 r,rm=load('logs/talk.jsonl');c,cm=load('data/checkouts.jsonl');coverage={'talk':rm,'issued':cm}
 if am:
  p,pm=load('data/customers.jsonl');coverage['customer_ledger']=pm
  return {'coverage':coverage,**morning(r,c,p,o)}
 when,n=CASES[i-1];return {'case':i,'time_kst':when,'coverage':coverage,**select(r,c,epoch(when),n,o)}