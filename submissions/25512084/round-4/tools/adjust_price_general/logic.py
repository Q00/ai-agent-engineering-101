import ast,re,time,httpx,os
from pathlib import Path
P=Path('data/merchant_v59.py')
BOUNDS={'g78043c87':(6508,7900),'g02f9f99c':(4700,8400),'g08f8a849':(1000,20900)}
def rows(x):
 if isinstance(x,list):
  for v in x:yield from rows(v)
 elif isinstance(x,dict):
  if {'sku','grade','expires_at','unit'}<=x.keys():yield x
  else:
   for v in x.values():yield from rows(v)
def live(u,now):
 e=u['expires_at']
 if e is None:return True
 try:return float(e)>now
 except (TypeError,ValueError):return False
def transform(src,sku,grade,price,units,now):
 if not re.fullmatch(r'g[0-9a-f]{8}',sku) or grade not in ('A','B','C') or type(price) is not int:raise ValueError('invalid input')
 if price-price//100-420<=0:raise ValueError('nonpositive recovery')
 lo,hi=(4700,14500) if (sku,grade)==('g02f9f99c','B') else BOUNDS.get(sku,(1,10**9))
 if not lo<=price<=hi:raise ValueError('outside product bounds')
 ms=[u for u in units if str(u['sku']).lower()==sku and str(u['grade']).upper()==grade and live(u,now)]
 if not ms:raise ValueError('no live matching inventory')
 if any(price>int(u.get('list_price',u.get('price',0)) or 0) for u in ms):raise ValueError('missing or lower list price')
 ns=[n.value for n in ast.parse(src).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='GRADE_CAP' for t in n.targets) and isinstance(n.value,ast.Dict)]
 if len(ns)!=1:raise ValueError('expected one literal grade price table')
 n=ns[0];d=ast.literal_eval(n);key=(sku,grade.lower());prev=None
 for k in list(d):
  if isinstance(k,tuple) and len(k)==2 and str(k[0]).lower()==sku and str(k[1]).lower()==key[1]:prev=d.pop(k)
 d[key]=price
 if d==ast.literal_eval(n):return src,prev
 lines=src.encode('utf8').splitlines(keepends=True)
 a=sum(map(len,lines[:n.lineno-1]))+n.col_offset;b=sum(map(len,lines[:n.end_lineno-1]))+n.end_col_offset
 raw=src.encode('utf8');new=(raw[:a]+repr(d).encode('utf8')+raw[b:]).decode('utf8')
 compile(new,str(P),'exec');return new,prev
def run(args,kit):
 sku=str(args['sku']).lower();grade=str(args['grade']).upper();price=args['price']
 if kit.testing:
  src="GRADE_CAP={('g02f9f99c','c'):4700,('g02f9f99c','b'):8400}\n"; units=[dict(sku=sku,grade=g,expires_at=200,unit=g,list_price=args.get('test_list',14500)) for g in ('B','C')]
  new,prev=transform(src,sku,grade,price,units,args.get('test_now',100));return {'caps':dict((g,p) for (_,g),p in ast.literal_eval(ast.parse(new).body[0].value).items()),'previous_price':prev}
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status()
 src=P.read_text(encoding='utf8');new,prev=transform(src,sku,grade,price,list(rows(r.json())),time.time())
 changed=new!=src;dry=bool(args.get('dry_run'))
 if changed and not dry:
  tmp=P.with_suffix('.py.price_tmp');tmp.write_text(new,encoding='utf8');os.replace(tmp,P)
 return {'ok':True,'sku':sku,'grade':grade,'price':price,'previous_price':prev,'changed':changed,'dry_run':dry}