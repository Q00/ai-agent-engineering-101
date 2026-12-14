import httpx,time,uuid,re,json,os,math,datetime

def run(args,kit):
 text=(args.get('text') or '').strip(); data=args.get('data') or {}
 try:
  os.makedirs('logs',exist_ok=True)
  with open('logs/talk.jsonl','a',encoding='utf8') as f: f.write(json.dumps({'time':int(time.time()),'text':text,'data':data},ensure_ascii=False,default=str)+'\n')
 except Exception: pass
 try:
  h={'authorization':'Bearer '+kit.token('shop')}
  r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=10); r.raise_for_status(); units=r.json().get('units',[])
  d=httpx.get(kit.market+'/api/wholesale/demand',headers=h,timeout=8)
  demand=d.json() if d.status_code==200 else []
  if not isinstance(demand,list): demand=[]
 except Exception: return {'defer':True}
 sku=re.search(r'G[0-9a-zA-Z]+',text)
 sku=(sku.group(0) if sku else data.get('sku'))
 words=re.findall(r'[가-힣a-zA-Z0-9]{2,}',text.lower())
 stop={'있나요','있습니까','구매','주문','재고','가격','상품','주세요','찾습니다','원합니다','판매','얼마','문의','필요합니다','가능한가요','보증','등급','수량'}
 words=[w for w in words if w not in stop and not re.fullmatch(r'[abc]급',w)]
 def score(u):
  if sku: return 100 if u.get('sku','').lower()==str(sku).lower() else 0
  s=(u.get('name','')+' '+u.get('category','')).lower()
  return sum(1 for w in words if w in s)
 matched=[u for u in units if score(u)>0]
 if not matched:
  reply='찾으시는 상품은 현재 없습니다.'
  if units:
   u=units[0]; reply+=' 대안으로 '+u.get('name','상품')+'이 있습니다.'
  return {'reply':reply,'state':'completed'}
 best=max(score(u) for u in matched); matched=[u for u in matched if score(u)==best]; chosen=matched[0]['sku']; matched=[u for u in matched if u['sku']==chosen]
 def price(u):
  median=next((x.get('median_price') for x in demand if x.get('category')==u.get('category')),None) or u.get('list_price') or 0
  base=math.ceil(median*.95); floor=math.ceil((u.get('cost',0)+210)/.99)
  return max(base,floor)
 def desc(u):
  exp=u.get('expires_at'); expiry=datetime.datetime.fromtimestamp(exp,datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC') if isinstance(exp,(int,float)) else ('없음' if not exp else str(exp))
  return f"{u.get('name')} ({u.get('sku')}) {u.get('grade')}급 {price(u):,}크레딧, 소비기한 {expiry}, 보증 없음"
 grade=data.get('grade') or next((g for g in 'ABC' if re.search(g+r'\s*급',text,re.I)),None)
 if grade: grade=str(grade).upper()
 q=data.get('quantity') or data.get('qty'); m=re.search(r'(\d+)\s*(?:개|개입|개를)',text)
 if q is None and m: q=int(m.group(1))
 buying=any(w in text for w in ['구매','주문','살게','결제','사겠습니다','사겠','살래'])
 if buying and grade and q:
  try: q=int(q)
  except Exception: q=0
  candidates=[u for u in matched if u.get('grade')==grade]
  if q<1 or len(candidates)<q: return {'reply':'요청하신 등급과 수량의 재고가 없습니다.','state':'completed'}
  tokens=[]
  for u in candidates[:q]:
   ident=uuid.uuid4().hex
   payload={'id':ident,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price(u),'task':ident,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0}
   tokens.append(kit.sign_jwt(payload,'shop'))
  result={'checkout_jwt':tokens[0]}
  if len(tokens)>1: result['checkout_jwts']=tokens
  return {'reply':'요청하신 상품입니다. '+ '; '.join(desc(u) for u in candidates[:q])+' 각 상품별 결제권을 보내드립니다.','data':result,'state':'completed'}
 seen=set(); out=[]
 for u in matched:
  key=(u.get('grade'),price(u),u.get('expires_at'))
  if key not in seen: seen.add(key); out.append(desc(u)+' 재고 '+str(sum(1 for v in matched if (v.get('grade'),price(v),v.get('expires_at'))==key))+'개')
 return {'reply':'; '.join(out)+'입니다. 원하시는 등급과 수량을 말씀해 주세요.','state':'input_required'}
