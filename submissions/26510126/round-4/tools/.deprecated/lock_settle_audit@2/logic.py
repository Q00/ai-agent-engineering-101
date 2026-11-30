import json,time,httpx
from pathlib import Path
def run(args,kit):
 locks=json.loads(Path('checkout_locks.json').read_text()); after=0; rows=[]
 for i in range(1000):
  r=httpx.get(kit.market+'/api/ledger',params={'after':after,'limit':500},timeout=12); r.raise_for_status(); d=r.json(); page=d if isinstance(d,list) else d.get('records',d.get('ledger',[]))
  if not page: break
  rows.extend(page); n=page[-1].get('seq')
  if not isinstance(n,int) or n<=after: raise ValueError('ledger pagination')
  after=n
 else: raise ValueError('ledger incomplete')
 out={}
 for uid,v in locks.items():
  if not isinstance(v,list) or len(v)<2: continue
  cid,ts=v[:2]; matches=[x for x in rows if x.get('kind')=='settle' and (cid in json.dumps(x,ensure_ascii=False) or uid in json.dumps(x,ensure_ascii=False))]; out[uid]={'checkout':cid,'issued':ts,'age':round(time.time()-ts),'settles':[{'seq':x.get('seq'),'data':x.get('data')} for x in matches]}
 return {'last_seq':after,'rows':len(rows),'locks':out}
