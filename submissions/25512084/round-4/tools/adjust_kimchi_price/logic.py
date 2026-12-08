import os,re,time,httpx
from pathlib import Path
from datetime import datetime
P=Path('data/merchant_v59.py')
SKU='g02f9f99c'
PAT=re.compile(r"\(\s*['\"]g02f9f99c['\"]\s*,\s*['\"][cC]['\"]\s*\)\s*:\s*(\d+)")
def expiry(x):
 try:
  try: t=float(x)
  except (ValueError,TypeError): return datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp()
  return t/1000 if t>100000000000 else t
 except (ValueError,TypeError):return 0

def candidates(x):
 if isinstance(x,list):
  for i in x:yield from candidates(i)
 elif isinstance(x,dict):
  if str(x.get('sku','')).lower()==SKU and str(x.get('grade','')).upper()=='C':yield x
  else:
   for i in x.values():yield from candidates(i)

def stage(src,price,inv,now):
 hits=list(PAT.finditer(src))
 if len(hits)!=1:raise ValueError('expected exactly one C-grade entry')
 m=hits[0];old=int(m[1]);rows=[u for u in candidates(inv) if expiry(u.get('expires_at'))>now]
 if not rows:raise ValueError('no live C-grade units')
 if price<4700 and (price>old or len(rows)!=1 or any(expiry(u['expires_at'])-now>7200 for u in rows)):
  raise ValueError('sub-4700 requires one verified imminently expiring C unit')
 if any(price>int(u.get('list_price') or u.get('price') or 0) for u in rows):raise ValueError('above official price or no price data')
 return src[:m.start(1)]+str(price)+src[m.end(1):],old,rows

def run(args,kit):
 p=args['price']
 if type(p) is not int or not 1000<=p<=8400 or p-p//100-210<=0:raise ValueError('price out of bounds')
 if kit.testing:src=args['_src'];inv=args['_inv'];now=args['_now']
 else:
  r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();inv=r.json();src=P.read_text(encoding='utf-8');now=time.time()
 new,old,rows=stage(src,p,inv,now)
 compile(new,str(P),'exec')
 updated=not kit.testing and not args.get('dry_run') and new!=src
 if updated:
  tmp=P.with_suffix('.py.kimchi_tmp');tmp.write_text(new,encoding='utf-8');os.replace(tmp,P)
 return {'price':p,'previous':old,'updated':updated,'units':len(rows),'remaining_shelf_seconds':int(min(expiry(u['expires_at']) for u in rows)-now),'estimated_net':p-p//100-210}
