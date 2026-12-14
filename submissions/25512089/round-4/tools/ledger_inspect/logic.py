import httpx
def run(args,kit):
 if kit.testing: return {'mine': [], 'recent_sales': []}
 n=min(max(int(args.get('limit',500)),1),500)
 r=httpx.get(kit.market+'/api/ledger',params={'after':-n},timeout=25); r.raise_for_status(); data=r.json(); entries=data if isinstance(data,list) else data.get('entries',[])
 keys=['chanarun',kit.shop_url.lower().rstrip('/').replace('/.well-known/agent-card.json','')]
 mine=[x for x in entries if any(k and k in str(x.get('data',{})).lower() for k in keys)]
 sales=[{'seq':x['seq'],'data':x['data']} for x in entries if x.get('kind')=='settle']
 return {'count':len(entries),'mine':mine[-20:],'recent_sales':sales[-12:]}