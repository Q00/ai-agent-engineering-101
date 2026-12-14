SALE_FROM=1797238800;SALE_DEF=70;SALE_PCT={'G9c9f8f94':80,'G4e4eabdb':80}
BR='Kiro Select | '
SUMMARY='A등급만 들이는 Kiro Select | 마감 세일: 오늘 23:59까지 재고 전 품목 할인. 삼성 50인치 TV·삼성 298L 냉장고 20%, 나머지 30%. 72시간 보증, 배송·설치비 없음'
TAGS=('마감 세일 {}% · ','마감 할인 {}% · ','23:59까지 {}% 할인 · ')
def sale_pct(u,t):
 if t<SALE_FROM or not isinstance(u,dict):return None
 return SALE_PCT.get(u.get('sku'),SALE_DEF)
def sale_bounds(u,p,t):
 v=_sale_b(u,p,t);s=sale_pct(u,t)
 if v and s:return max(1,v[0]*s//100),max(1,v[1]*s//100)
 return v
def sale_fp(u,p,t):
 n=_sale_fp(u,p,t);s=sale_pct(u,t)
 return max(1,n*s//100) if n and s else n
def sale_text(x,d,p,rows,t):
 u=next((v for v in d.get('units',[]) if v.get('unit')==x.get('unit')),None);s=sale_pct(u,t)
 if not s:return x
 if not any(str(y.get('text','')).startswith(SUMMARY[:40]) for y in rows if t-y.get('at',0)<3600):return dict(x,text=SUMMARY)
 seen={y.get('text') for y in rows if t-y.get('at',0)<7200};txt=x['text'];D=globals().get('DEEP')
 if '정리 특가' in txt and D:
  r=u['list_price'];txt=txt.replace(f'{r*D[1]//100:,}원(',f'{first_price(u,p,t):,}원(',1)
 if txt.endswith('전액 환불'):txt+=', 배송·설치비 없음'
 for g in TAGS:
  c=txt.replace(BR,BR+g.format(100-s),1)
  if len(c)<=160 and c not in seen:return dict(x,text=c)
 return dict(x,text=txt) if len(txt)<=160 and txt not in seen else x
def sale_make(d,sku,p,categories,held,rows,t):
 x=_sale_mk(d,sku,p,categories,held,rows,t)
 if not(isinstance(x,dict) and x.get('ok') and isinstance(x.get('text'),str)):return x
 try:return sale_text(x,d,p,rows,t)
 except Exception:return x
g=globals()
if 'bounds' in g and g['bounds'].__name__!='sale_bounds':_sale_b=g['bounds'];bounds=sale_bounds
if 'first_price' in g and g['first_price'].__name__!='sale_fp':_sale_fp=g['first_price'];first_price=sale_fp
if 'make' in g and g['make'].__name__!='sale_make':_sale_mk=g['make'];make=sale_make
def run(args,kit):return {'ok':False,'error':'library: shop_response and shop_publicity load this file'}
