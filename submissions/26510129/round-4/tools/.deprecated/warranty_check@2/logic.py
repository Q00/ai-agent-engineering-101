import httpx,json
def run(args,kit):
 c=httpx.Client(timeout=15,headers={'authorization':'Bearer '+kit.token('shop')}); order=args['order']; r=c.get(kit.market+'/api/ledger/sealed',params={'order':order}); out={'sealed':[r.status_code,r.text], 'matches':[]}
 for i in range(100):
  v=c.get(kit.market+'/api/ledger',params={'after':i*1000,'limit':1000}).json()
  if not isinstance(v,list) or not v: break
  out['matches'] += [x for x in v if order in json.dumps(x,ensure_ascii=False)]
  if len(v)<1000: break
 bank=c.get(kit.market+'/entities/bank/.well-known/agent-card.json').json(); out['bank']=bank.get('skills',[]); return out