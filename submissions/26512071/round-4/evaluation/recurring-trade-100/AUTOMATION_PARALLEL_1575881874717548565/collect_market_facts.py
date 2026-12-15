"""Public GET facts only; no quote POST/reservation/payment/model authorization."""
import datetime,hashlib,json,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]; STAGE=Path(__file__).resolve().parent
OUT=STAGE/'market_facts';OUT.mkdir(exist_ok=True)
base='https://market.ourolabs.ai'
paths=['/entities/wholesale/.well-known/agent-card.json','/entities/forum/.well-known/agent-card.json','/entities/model/.well-known/agent-card.json','/api/catalog','/api/forum?role=buyer','/api/chain','/api/agents']
manifest=[]
for i,path in enumerate(paths):
 rec={'url':base+path,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'method':'GET'}
 try:
  with urllib.request.urlopen(urllib.request.Request(base+path,headers={'Cache-Control':'no-cache'}),timeout=30) as r: raw=r.read();rec['status']=r.status
  p=OUT/(str(i)+'.json');p.write_bytes(raw);rec.update(file=str(p.relative_to(STAGE)),sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
  obj=json.loads(raw);rec['shape']=list(obj) if isinstance(obj,dict) else {'type':type(obj).__name__,'count':len(obj)}
 except Exception as e: rec['error']=type(e).__name__+':'+str(e)
 manifest.append(rec)
(OUT/'MANIFEST.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
import sys
sys.path.insert(0,str(ROOT))
import demand_facts
obs=demand_facts.collect(ROOT)
(OUT/'own_raw_demand.json').write_text(json.dumps(obs,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'public':manifest,'own_observation_count':len(obs['observations']),'sources':obs['sources']},ensure_ascii=False,indent=2))
