import httpx,json

def run(args,kit):
 paths=[args['path']] if args.get('path') else ['/.well-known/agent-card.json','/entities/board/.well-known/agent-card.json','/api/shops','/api/ledger']
 out={}
 for p in paths:
  if not isinstance(p,str) or not p.startswith('/') or p.startswith('//'): raise ValueError('invalid path')
  try:
   r=httpx.get('https://market.ourolabs.ai'+p,timeout=8); out[p]={'status':r.status_code,'text':r.text[:30000]}
  except Exception as e:out[p]={'error':str(e)}
 with open('test_market_snapshot.json' if kit.testing else 'market_snapshot.json','w',encoding='utf-8') as f:json.dump(out,f,ensure_ascii=False)
 return out
