import json,re,os,time,httpx
HOLD='customers/_held.json'
def run(args,kit):
 t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
 us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
 try: h=json.load(open(HOLD))
 except: h={}
 h={k:v for k,v in h.items() if now-v.get('ts',0)<600 and v.get('who')!=who}
 names={u.get('sku'):u.get('name','') for u in us}; picks=[]
 for s,n in names.items():
  if any(w in t for w in re.findall(r'[가-힣]{2,}',n)) or s.lower() in t.lower(): picks.append(s)
 if not picks:
  for s,n in names.items():
   if any(x in n for x in ('생수','계란')) and any(x in t for x in ('생수','계란')): picks.append(s)
 picks=picks[:3]; js=[]; lines=[]
 for s in picks:
  avail=[u for u in us if u.get('sku')==s and u.get('unit') not in h]
  if not avail: continue
  u=sorted(avail,key=lambda x:({'A':0,'B':1,'C':2}.get(x.get('grade'),3),x.get('expires_at',1e20)))[0]
  p=int(u.get('price') or u.get('list_price') or round(float(u.get('cost',0))*1.45+210,-2))
  k=u['unit']+'-'+str(int(now*1000)); payload={'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24}
  js.append(kit.sign_jwt(payload,'shop')); h[u['unit']]={'who':who,'ts':now}; lines.append(f"{u.get('name')}는 {u.get('grade')}등급, {p}크레딧")
 os.makedirs('customers',exist_ok=True); json.dump(h,open(HOLD,'w'))
 if not lines: return {'text':'죄송합니다. 요청하신 상품은 현재 구매 가능한 재고가 없습니다.'}
 out={'text':' '.join(lines)+'. 서명된 checkout_jwt를 함께 보내드리니 확인 후 결제해 주세요.','data':{'checkout_jwt':js[0],'checkout_jwts':js}}
 return out