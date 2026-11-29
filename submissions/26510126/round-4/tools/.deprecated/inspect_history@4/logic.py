import httpx,json,os
def run(args,kit):
 p='tools/.deprecated/customer_handler@74/logic.py'
 with open(p) as f: code=f.read()
 r=httpx.get(kit.market+'/entities/clearing/.well-known/agent-card.json',timeout=10)
 return {'code':code,'clearing':r.json()}
