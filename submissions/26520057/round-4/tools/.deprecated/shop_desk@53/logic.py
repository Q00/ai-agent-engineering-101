import json,re,os,time,math,httpx

def run(args,kit):
 t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
 raw=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
 def left(u):
  x=u.get('expires_at')
  if x is None:return 1e99
  try:return float(x)-now
  except:return 1e99
 us=[u for u in raw if left(u)>1800]
 try:
  z=httpx.get(kit.market+'/api/catalog',timeout=8).json(); z=z.get('items',z) if isinstance(z,dict) else z
 except: z=[]
 lp={x.get('sku'):float(x.get('list_price') or 0) for x in z if isinstance(x,dict) and x.get('sku')}
 groups={}
 for u in us: groups.setdefault(u.get('sku'),[]).append(u)
 words=re.findall(r'[가-힣]{2,}',t); picks=[]
 for s,a in groups.items():
  if any(w in str(a[0].get('name','')) for w in words): picks.append(s)
 for m in re.findall(r'(?i)G[0-9a-f]{8}',t):
  s='G'+m[1:].lower()
  if s in groups and s not in picks:picks.append(s)
 js=[]; items=[]
 for s in picks[:3]:
  a=sorted(groups[s],key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),-left(u)))
  u=a[0]; c=float(u.get('cost') or 0); p=int(math.ceil((c*1.45+210)/100)*100)
  if lp.get(s):p=min(p,int(math.ceil(lp[s]*.69/100)*100))
  k=u.get('unit','unit')+'-'+str(int(now*1000))
  js.append(kit.sign_jwt({'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'))
  items.append((u,p))
 if not items:return {'text':'죄송합니다, 찾으시는 상품은 지금 없습니다.'}
 text=' / '.join(f'{u.get("name")} {p:,}크레딧, {u.get("grade")}등급' for u,p in items)+'입니다. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.'
 return {'text':text,'data':{'checkout_jwt':js[0],'checkout_jwts':js}}