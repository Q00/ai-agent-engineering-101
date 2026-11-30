import json,time,fcntl,os
from pathlib import Path
import httpx

def run(args,kit):
 p=Path('test_policy_locks.json' if kit.testing else 'checkout_locks.json'); wp=Path('test_policy_wallet.jsonl' if kit.testing else 'logs/wallet.jsonl'); now=time.time()
 with p.open() as f: initial=json.load(f)
 due={u:v for u,v in initial.items() if isinstance(v,list) and len(v)==2 and isinstance(v[1],(int,float)) and now-v[1]>=10800}
 if not due:return {'released':[], 'held':{}, 'reason':'no expired reservations'}
 rows=[]; after=0
 for i in range(1000):
  r=httpx.get(kit.market+'/api/ledger',params={'after':after,'limit':500},timeout=12);r.raise_for_status(); d=r.json(); page=d if isinstance(d,list) else d.get('records',d.get('ledger',[]))
  if not page:break
  n=page[-1].get('seq')
  if not isinstance(n,int) or n<=after:raise ValueError('ledger pagination incomplete')
  rows.extend(page);after=n
 else:raise ValueError('ledger pagination incomplete')
 wallet=[json.loads(x) for x in wp.read_text().splitlines() if x.strip()]; wallet=sorted((r for r in wallet if r.get('wallet')=='shop' and isinstance(r.get('ts'),(int,float)) and isinstance(r.get('tokrw'),(int,float))),key=lambda r:r['ts'])
 held={}; eligible={}
 for u,(cid,ts) in due.items():
  if any(x.get('kind')=='settle' and (cid in json.dumps(x,ensure_ascii=False) or u in json.dumps(x,ensure_ascii=False)) for x in rows):held[u]='settled';continue
  pre=[x for x in wallet if x['ts']<=ts]; post=[x for x in wallet if x['ts']>ts]
  if not pre or ts-pre[-1]['ts']>180 or not post or now-post[-1]['ts']>180:held[u]='wallet observation incomplete';continue
  seq=[pre[-1]]+post
  if any(b['ts']-a['ts']>180 for a,b in zip(seq,seq[1:])):held[u]='wallet observation gap';continue
  if any(b['tokrw']>a['tokrw'] for a,b in zip(seq,seq[1:])):held[u]='wallet rise without matching settle';continue
  eligible[u]=[cid,ts]
 released=[]
 with p.open('r+',encoding='utf8') as f:
  fcntl.flock(f,fcntl.LOCK_EX); current=json.load(f)
  for u,v in eligible.items():
   if current.get(u)==v:del current[u];released.append(u)
   else:held[u]='reservation changed'
  if released:f.seek(0);json.dump(current,f,ensure_ascii=False);f.truncate();f.flush();os.fsync(f.fileno())
 return {'released':released,'held':held,'ledger_last_seq':after}
