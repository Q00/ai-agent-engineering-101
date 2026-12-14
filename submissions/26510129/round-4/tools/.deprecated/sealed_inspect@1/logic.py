import httpx
def run(args,kit):
 out={}
 for path in ['/api/ledger/sealed','/entities/clearing/.well-known/agent-card.json']:
  r=httpx.get(kit.market+path,timeout=12);out[path]={'status':r.status_code,'body':r.text[:24000]}
 return out
