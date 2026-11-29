import json,httpx

def run(args,kit):
 toks=[str(x).lower() for x in args.get('tokens',['빵','돼지고기','두부','라면','혼합22곡'])]
 try: data=json.load(open('catalog.json'))
 except Exception: data=[]
 def walk(x):
  if isinstance(x,dict):
   yield x
   for v in x.values(): yield from walk(v)
  elif isinstance(x,list):
   for v in x: yield from walk(v)
 rows=[]
 for x in walk(data):
  if not isinstance(x,dict): continue
  s=' '.join(str(x.get(k,'')) for k in ('name','title','product_name','item_name','sku')).lower()
  if any(t in s for t in toks) and x.get('sku'): rows.append(x)
 h={'authorization':'Bearer '+kit.token('shop')}; out={'candidates':rows[:100]}
 for p in ('/api/supply-prices','/api/restock'):
  try: out[p]=httpx.get(kit.market+p,headers=h,timeout=15).json()
  except Exception as e: out[p]={'error':str(e)}
 open('restock_candidates.json','w').write(json.dumps(out,ensure_ascii=False))
 return out
