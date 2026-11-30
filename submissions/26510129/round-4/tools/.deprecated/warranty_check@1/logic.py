import httpx
def run(args,kit):
 c=httpx.Client(timeout=15,headers={'authorization':'Bearer '+kit.token('shop')}); out={}
 for key,path,params in [('sealed','/api/ledger/sealed',{'order':args['order']}),('ledger','/api/ledger',{'order':args['order']}),('bank','/entities/bank/.well-known/agent-card.json',None),('clearing','/entities/clearing/.well-known/agent-card.json',None)]:
  r=c.get(kit.market+path,params=params); out[key]={'status':r.status_code,'body':r.text[:25000]}
 return out