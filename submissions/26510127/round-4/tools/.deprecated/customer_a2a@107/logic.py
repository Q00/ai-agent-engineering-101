import time,re,uuid,httpx

def walk(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from walk(v)
 elif isinstance(x,list):
  for v in x: yield from walk(v)
def run(a,kit):
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); inv=r.json(); rows=[]
 for d in walk(inv):
  if not isinstance(d,dict): continue
  sku=d.get('sku') or d.get('item') or d.get('product_sku'); unit=d.get('unit') or d.get('unit_id') or d.get('id'); name=d.get('name') or d.get('product_name') or d.get('product'); cat=str(d.get('category') or '').split('>')[-1].strip()
  if sku and unit and (name or cat): rows.append((d,str(sku),str(name or ''),cat))
 text=str(a.get('text') or ''); words=set(re.findall(r'[가-힣]{2,}',text)); ms=[x for x in rows if x[1] in text or any(w in x[2] or w in x[3] for w in words)]
 if not ms:
  cs=[]
  for d,s,n,c in rows:
   if c and c not in cs: cs.append(c)
  return {'reply':'현재 보유 카테고리: '+(', '.join(cs) if cs else '없음')}
 rank={'A+':5,'A':4,'B+':3,'B':2,'C':1,'신품':5,'새상품':5}; groups={}
 for d,s,n,c in ms: groups.setdefault(s,[]).append((d,s,n,c))
 vals=[]
 for s,gs in groups.items():
  gs.sort(key=lambda x:rank.get(str(x[0].get('grade') or x[0].get('current_grade') or x[0].get('condition') or '미상'),0),reverse=True); d,_,n,c=gs[0]; g=d.get('grade') or d.get('current_grade') or d.get('condition') or '미상'; lp=int(d.get('list_price') or d.get('price') or d.get('msrp') or d.get('original_price') or 0); sale=max(300,int(lp*.6)); vals.append((d,s,n,g,lp,sale,len(gs)))
 reply='마감 정리 세일입니다! '+'; '.join(f'{n} {cnt}개, 현재 등급 {g}, 마감 정리 세일가 {sale} credits (정가 {lp} credits)' for d,s,n,g,lp,sale,cnt in vals)+'. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
 if not re.search(r'동의|결제|checkout|구매|살게|사겠습니다|주문|진행',text,re.I): return {'reply':reply}
 d,s,n,g,lp,sale,cnt=vals[0]; p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':s,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':d.get('unit') or d.get('unit_id') or d.get('id'),'cert':d.get('cert',''),'claim':g,'warranty_hours':72,'private':True}; return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}