import json,os,re,time,httpx,math

def run(args,kit):
 t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
 inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
 def hours(u):
  x=u.get('expires_at')
  if x is None: return None
  try: return (float(x)-now)/3600
  except: return None
 inv=[u for u in inv if hours(u) is None or hours(u)>0.5]
 try:
  z=httpx.get(kit.market+'/api/catalog',timeout=8).json(); cat=z.get('items',[]) if isinstance(z,dict) else z; lp={x['sku']:float(x.get('list_price') or 0) for x in cat if x.get('sku')}
 except: lp={}
 try: hold=json.load(open('customers/_held.json'))
 except: hold={}
 hold={k:v for k,v in hold.items() if isinstance(v,dict) and now-v.get('ts',0)<600 and v.get('who')!=who}
 groups={}
 for u in inv: groups.setdefault(u.get('sku'),[]).append(u)
 words=re.findall(r'[가-힣]{2,}',t); picks=[]
 for s,us in groups.items():
  if any(w in us[0].get('name','') for w in words): picks.append(s)
 picks=picks[:3]; js=[]; items=[]
 for s in picks:
  us=[u for u in groups[s] if u.get('unit') not in hold]
  us.sort(key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),3),-(hours(u) or 1e9)))
  if not us: continue
  u=us[0]; c=float(u.get('cost') or 0); p=int(math.ceil((c*1.45+210)/100)*100)
  if lp.get(s): p=min(p,int(math.ceil(lp[s]*.69/100)*100))
  key=u.get('unit','unit')+'-'+str(int(now*1000)); payload={'id':key,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':key,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
  js.append(kit.sign_jwt(payload,'shop')); hold[u.get('unit')]={'who':who,'ts':now}; items.append((u,p))
 os.makedirs('customers',exist_ok=True); json.dump(hold,open('customers/_held.json','w'))
 if items: txt='실제 재고 기준으로 '+ ' / '.join(u.get('name','')+' '+str(p)+'크레딧, '+str(u.get('grade'))+'등급' for u,p in items)+'. 서명된 checkout_jwt를 함께 보내드리니 바로 결제하시면 됩니다.'
 else: txt='죄송합니다. 문의하신 상품은 현재 재고가 없습니다.'
 out={'text':txt}
 if js: out['data']={'checkout_jwt':js[0],'checkout_jwts':js}
 return out