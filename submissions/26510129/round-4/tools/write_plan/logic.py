import json, math, os, httpx

def run(args,kit):
 r=httpx.get(kit.market+'/api/catalog',timeout=15); r.raise_for_status(); d=r.json(); catalog=d if isinstance(d,list) else d.get('items',d.get('catalog',[])); by={x['sku']:x for x in catalog}
 items=args.get('items',[]); missing=[x.get('sku') for x in items if x.get('sku') not in by]
 if missing: return {'error':'unknown sku','skus':missing}
 plan={}
 if not kit.testing and os.path.exists('plan.json'):
  with open('plan.json',encoding='utf8') as f: plan=json.load(f)
 if not isinstance(plan,dict): return {'error':'invalid plan format'}
 for sku in args.get('remove',[]): plan.pop(sku,None)
 for x in items:
  sku=x['sku']; c=by[sku]; prices=x['price']; p={k:x[k] for k in ('sku','short','words','target','price','min_hours')};
  if 'buy' in x: p['buy']=x['buy']
  p.update({k:c.get(k) for k in ('list_price','shelf_hours','kind','name')}); p['max_cost']={g:math.floor(v*.99-210-max(800,v*.10)) for g,v in prices.items()}; plan[sku]=p
 if not kit.testing:
  with open('plan.json','w',encoding='utf8') as f: json.dump(plan,f,ensure_ascii=False,indent=2)
 return {'plan':plan}
