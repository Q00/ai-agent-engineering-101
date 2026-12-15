import httpx

def run(args,kit):
 if not isinstance(args,dict): return {'error':'invalid_args'}
 mode=args.get('mode'); h={'authorization':'Bearer '+kit.token('shop')}
 if mode=='post':
  pid=args.get('post_id')
  if type(pid) is not int or pid<1: return {'error':'invalid_post_id'}
  r=httpx.get(kit.market+'/api/forum',params={'since':pid-1,'limit':100},headers=h,timeout=20); r.raise_for_status(); d=r.json()
  rows=d if isinstance(d,list) else d.get('posts') if isinstance(d,dict) else None
  if not isinstance(rows,list): return {'error':'unexpected_response'}
  found=[p for p in rows if isinstance(p,dict) and p.get('id')==pid]
  if len(found)!=1: return {'error':'not_found' if not found else 'duplicate_id','post':None}
  replies=[p for p in rows if isinstance(p,dict) and p.get('thread')==pid]
  return {'post':found[0],'replies_in_page':replies,'page_count':len(rows),'replies_complete':False}
 if mode=='catalog':
  q=args.get('query')
  if not isinstance(q,list) or not q or len(q)>5 or any(not isinstance(t,str) or not t for t in q): return {'error':'invalid_query'}
  r=httpx.get(kit.market+'/api/catalog',headers=h,timeout=20); r.raise_for_status(); d=r.json()
  rows=d if isinstance(d,list) else d.get('items',d.get('products')) if isinstance(d,dict) else None
  if not isinstance(rows,list): return {'error':'unexpected_response'}
  matches=[p for p in rows if isinstance(p,dict) and any(t.casefold() in str(p.get(f,'')).casefold() for t in q for f in ('name','category','sku'))]
  return {'items':[{f:p.get(f) for f in ('sku','name','kind','list_price','category')} for p in matches], 'total_matches':len(matches)}
 return {'error':'invalid_mode'}
