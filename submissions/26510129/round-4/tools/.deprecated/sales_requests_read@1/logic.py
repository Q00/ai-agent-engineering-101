import httpx,json,os
def run(args,kit):
 out={}
 for p in ['/entities/clearing/.well-known/agent-card.json','/api/ledger']:
  try:
   r=httpx.get(kit.market+p,timeout=8);out[p]={'status':r.status_code,'body':r.json()}
  except Exception as e:out[p]={'error':str(e)}
 try:
  with open('unmet_requests.jsonl',encoding='utf-8') as f:out['unmet_requests']=[json.loads(x) for x in f if x.strip()][-30:]
 except FileNotFoundError:out['unmet_requests']=[]
 return out