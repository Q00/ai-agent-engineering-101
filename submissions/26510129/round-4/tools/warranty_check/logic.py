import httpx,json
def run(args,kit):
 c=httpx.Client(timeout=15,headers={'authorization':'Bearer '+kit.token('shop')}); order=args['order']; r=c.get(kit.market+'/api/ledger/sealed',params={'order':order}); out={'sealed':[r.status_code,r.text], 'matches':[], 'chain':c.get(kit.market+'/api/chain').json()}; after=0
 for i in range(500):
  v=c.get(kit.market+'/api/ledger',params={'after':after}).json()
  if not isinstance(v,list) or not v: break
  out['matches'] += [x for x in v if order in json.dumps(x,ensure_ascii=False)]
  after=v[-1]['seq']
  if len(v)<500: break
 out['last_seq']=after; return out