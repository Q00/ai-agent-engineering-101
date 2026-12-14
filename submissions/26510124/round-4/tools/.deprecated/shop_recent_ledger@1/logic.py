import json,time,httpx
from pathlib import Path

def run(args,kit):
 p=Path('state/shop/evidence_raw.json')
 try:
  d=json.loads(p.read_text())
  if not isinstance(d,dict) or not isinstance(d.get('raw'),dict) or not isinstance(d.get('observed_at'),int): raise ValueError('invalid snapshot')
  r=httpx.get(kit.market+'/api/ledger',params={'after':-500},timeout=20);r.raise_for_status();rows=r.json()
  if not isinstance(rows,list): raise ValueError('ledger is not an array')
  d['raw']['ledger']=rows;d['ledger_observed_at']=int(time.time())
  tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(d,ensure_ascii=False,separators=(',',':')));tmp.replace(p)
  return {'status':'ok','rows':len(rows),'snapshot_at':d['observed_at'],'ledger_observed_at':d['ledger_observed_at']}
 except Exception as e:return {'status':'error','error':str(e)}