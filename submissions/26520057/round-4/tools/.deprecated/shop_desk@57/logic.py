import json,re,os,time,math,httpx
HOLD='customers/_held.json'
def hrs(u):
 x=u.get('expires_at')
 if x is None:return None
 try:return (float(x)-time.time())/3600
 except:return None
def run(args,kit):
 t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
 us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
 try:H=json.load(open(HOLD))
 except:H={}
 H={k:v for k,v in H.items() if now-float(v.get('ts',0))<600}
 us=[u for u in us if (hrs(u) is None or hrs(u)>.5) and (u.get('unit') not in H or H[u['unit']].get('who')==who)]
 try:
  z=httpx.get(kit.market+'/api/catalog',timeout=8).json();z=z.get('items',z) if isinstance(z,dict) else z
  lp={x.get('sku'):float(x.get('list_price') or 0) for x in z if x.get('sku')}
 except:lp={}
 G={}
 for u in us:G.setdefault(u.get('sku'),[]).append(u)
 sk={'G'+x[1:].lower() for x in re.findall(r'(?i)G[0-9a-f]{8}',t)}
 words=[w for w in re.findall(r'[가-힣]{2,}',t) if w not in {'있나요','재고','가격','상품','주세요','부탁','확인'}]
 picks=list(sk & set(G))
 for s,g in G.items():
  if s not in picks and any(w in str(g[0].get('name','')) or w in s for w in words):picks.append(s)
 for s,g in G.items():
  if s not in picks and any(q in str(g[0].get('name','')) for q in ('쌈채소','계란','달걀')):picks.append(s)
 js=[];items=[]
 for s in picks[:3]:
  g=sorted(G[s],key=lambda u:{'A':0,'B':1,'C':2}.get(u.get('grade'),3));u=g[0];c=float(u.get('cost') or 0)
  p=int(math.ceil(((c*1.45+210)/.99)/100)*100)
  if lp.get(s):p=min(p,int(math.ceil(lp[s]*.69/100)*100))
  ident=u.get('unit')+'-'+str(int(now*1000)); payload={'id':ident,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':ident,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
  js.append(kit.sign_jwt(payload,'shop'));H[u['unit']]={'who':who,'ts':now};items.append((u,p))
 os.makedirs('customers',exist_ok=True);json.dump(H,open(HOLD,'w'))
 if not js:return {'text':'죄송합니다, 찾으시는 상품은 지금 없습니다.'}
 txt=' / '.join(f"{u.get('name')} {p:,}크레딧, {u.get('grade')}등급" for u,p in items)+'. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.'
 return {'text':txt,'data':{'checkout_jwt':js[0],'checkout_jwts':js}}
