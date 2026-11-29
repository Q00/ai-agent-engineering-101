import json,statistics,httpx

def run(args,kit):
 r=httpx.get(kit.market.rstrip('/')+'/api/ledger',params={'after':args.get('after',33000),'limit':args.get('limit',500)},timeout=10); r.raise_for_status(); d=r.json()
 rows=d if isinstance(d,list) else d.get('records',d.get('deals',d.get('settles',d.get('ledger',[]))))
 groups={}
 for x in rows:
  if not isinstance(x,dict): continue
  sku=x.get('sku') or x.get('item_sku') or x.get('item'); grade=x.get('grade',x.get('inventory_grade')); p=x.get('price',x.get('unit_price',x.get('sale_price',x.get('amount'))))
  if sku and grade in ('A','B','C') and isinstance(p,(int,float)) and p>0: groups.setdefault((str(sku),grade),[]).append(p)
 out={}
 for (sku,g),v in groups.items(): out.setdefault(sku,{})[g]={'price':statistics.median(v),'samples':len(v)}
 path='test_prices.json' if kit.testing else 'prices.json'
 with open(path,'w') as f: json.dump(out,f,ensure_ascii=False)
 return {'count':len(rows),'groups':sum(map(len,out.values())),'prices':out,'file':path}
