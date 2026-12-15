DEEP=(5,10);DEEP_FROM=1796619805;DTAG='정리 특가'
def deep_on(u,t):
 a=u.get('supplied_at') if isinstance(u,dict) else None
 return u.get('grade')=='C' and type(a) in (int,float) and t-max(a+345600,DEEP_FROM)>=172800
def deep_bounds(u,p,t):
 v=_prev_bounds6(u,p,t)
 if v and deep_on(u,t):r=u['list_price'];return (r*DEEP[0]+99)//100,r*DEEP[1]//100
 return v
def deep_fp(u,p,t):
 n=_prev_fp(u,p,t)
 return u['list_price']*DEEP[1]//100 if n and deep_on(u,t) else n
def deep_text(u,rows,t):
 r=u['list_price'];n=r*DEEP[1]//100;m=u['name'] if len(u['name'])<=40 else u['name'][:39]+'…'
 seen={y.get('text') for y in rows if t-y.get('at',0)<7200}
 for v in (f'{BRAND} | {DTAG} {m} {n:,}원(정가 {r:,}원) · 현재 C등급(보관 중 하락) · 72시간 안 고장 나면 전액 환불',
           f'{BRAND} | {DTAG} 정가 {r:,}원 → {n:,}원, {m} · 현재 C등급 · 72시간 안 고장 시 전액 환불',
           f'{BRAND} | {DTAG} {m} · 보관 중 C등급이 되어 정가의 {DEEP[1]}%인 {n:,}원 · 72시간 전액 환불 보증'):
  if len(v)<=160 and v not in seen:return v
def deep_make(d,sku,p,categories,held,rows,t):
 if not sku:
  try:
   L=max(rows,key=lambda y:y['at']) if rows else {}
   D={u['sku'] for u in d['units'] if deep_on(u,t)}
   if D and DTAG not in str(L.get('text','')):
    last={}
    for y in rows:last[y.get('sku')]=max(last.get(y.get('sku'),0),y['at'])
    for s in sorted(D,key=lambda k:(last.get(k,0),k)):
     x=_prev_make(d,s,p,categories,held,rows,t)
     if x.get('error')=='cooldown':return x
     if x.get('ok'):
      u=next(u for u in d['units'] if u['unit']==x['unit']);v=deep_text(u,rows,t)
      return dict(x,text=v) if v else x
  except Exception:pass
 return _prev_make(d,sku,p,categories,held,rows,t)
g=globals()
if 'bounds' in g and g['bounds'].__name__!='deep_bounds':_prev_bounds6=g['bounds'];bounds=deep_bounds
if 'first_price' in g and g['first_price'].__name__!='deep_fp':_prev_fp=g['first_price'];first_price=deep_fp
if 'make' in g and g['make'].__name__!='deep_make':_prev_make=g['make'];make=deep_make
def run(args,kit):return {'ok':False,'error':'library: shop_response and shop_publicity load this file'}
