import json,httpx
def run(args,kit):
 if args.get('mode')=='read':
  r=httpx.get(kit.shop_url.rstrip('/')+'/.well-known/agent-card.json',timeout=15);return {'status':r.status_code,'card':r.json()}
 if args.get('mode')!='write':return {'error':'invalid mode'}
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();b=r.json();inv=b.get('inventory',b);inv=inv if isinstance(inv,dict) else {'units':inv};items=inv.get('units',inv.get('items',[]));summary=inv.get('sku_summary',[]);skus={x.get('sku') for x in summary+items if isinstance(x,dict) and x.get('sku')}
 if not skus:return {'error':'inventory unavailable or empty; card unchanged','response_keys':list(b)}
 with open('card.json',encoding='utf8') as f:card=json.load(f)
 if 'G08f8a849' not in skus:
  card['description']=card.get('description','').replace('새청무 쌀 5kg A 13,500, ','')
  for s in card.get('skills',[]):
   s['description']=s.get('description','').replace('새청무 쌀, ','');s['examples']=[x for x in s.get('examples',[]) if '새청무' not in x]
 with open('card.json','w',encoding='utf8') as f:json.dump(card,f,ensure_ascii=False,indent=2)
 return {'written':True,'sku_count':len(skus),'card':card}
