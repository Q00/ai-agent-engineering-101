import httpx,json
def run(args,kit):
 r=httpx.get(kit.market+'/api/ledger',timeout=20);r.raise_for_status();data=r.json(); rows=data if isinstance(data,list) else data.get('ledger',[])
 mine=[x for x in rows if kit.name.lower() in json.dumps(x.get('data',{}),ensure_ascii=False).lower() or kit.shop_url in json.dumps(x.get('data',{}),ensure_ascii=False)]
 try:
  with open('unmet_requests.jsonl',encoding='utf-8') as f:unmet=[json.loads(x) for x in f if x.strip()][-30:]
 except FileNotFoundError:unmet=[]
 return {'matches':mine[-30:],'count':len(mine),'unmet_requests':unmet}
