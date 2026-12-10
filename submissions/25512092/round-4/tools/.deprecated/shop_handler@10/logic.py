import json,os,re,time,math,uuid,httpx

def run(a,k):
 t=a.get('text',''); ctx=a.get('context_id') or a.get('task_id') or 'x'
 if any(x in t for x in ['대량','많이','특별히']) or len(t)>500:return {'defer':True}
 tok=k.token('shop'); h={'authorization':'Bearer '+tok}
 try:
  r=httpx.get(k.market+'/api/inventory',headers=h,timeout=10); inv=r.json().get('units',[])
 except Exception:return {'defer':True}
 words=re.sub(r'(국내산|국산|\d+(?:\.\d+)?\s*(?:g|kg|개|봉)?|원)','',t.lower())
 def score(u):
  n=(u.get('name','')+' '+u.get('category','')).lower(); s=0
  for w in ['쌀','백미','현미','즉석밥','햇반','떡','과자','라면','생수','차','김치','두부','계란']:
   if w in words and w in n:s+=20
  return s
 cand=[u for u in inv if u.get('sku') and score(u)>0 and u.get('grade')!='C' or (u.get('sku') and score(u)>0)]
 if '쌀' in words:
  rice=[u for u in inv if any(x in (u.get('name','')+u.get('category','')) for x in ['쌀','백미','현미','즉석밥','햇반'])]
  cand=rice or [u for u in inv if any(x in (u.get('name','')+u.get('category','')) for x in ['떡','과자'])]
 if not cand:return {'defer':True}
 u=sorted(cand,key=lambda x:(-score(x),abs(int(x.get('list_price',0))-int(re.search(r'\d+',t).group()) if re.search(r'\d+',t) else 0)))[0]
 unit=u.get('unit'); state={}
 try: state=json.load(open('handler_state.json'))
 except: pass
 reserved=state.get(ctx)
 accept=any(x in t for x in ['살게요','살래요','그걸로 할게요','주세요']) and not any(x in t for x in ['보류','말고','안 살','생각해','다음에'])
 cost=float(u.get('cost',0)); floor=math.ceil((cost*1.1+210)/.99)
 lp=int(u.get('list_price',floor)); grade=u.get('grade','')
 if grade=='C': price=floor
 elif reserved: price=reserved['price']
 else:
  price=max(floor,lp)
  for q in [0.9,0.8]:
   if any(x in t for x in ['90','깎','할인']): price=max(floor,math.ceil(lp*q))
 msg=f"{u.get('name')} (등급 {grade}, {price:,}크레딧)"
 if not accept:
  with open('ledger.jsonl','a') as f:f.write(json.dumps({'customer':a.get('claimed_from',''),'message':t,'sku':u.get('sku'),'asked_price':None,'final_price':price,'sold':False,'result':'inquiry','kind':'inquiry'},ensure_ascii=False)+'\n')
  return {'reply':msg+'입니다. 구매 원하시면 “살게요”라고 말씀해 주세요.','state':'input_required'}
 if reserved and reserved.get('unit')!=unit:return {'defer':True}
 if any(v.get('unit')==unit for v in state.values() if isinstance(v,dict)):return {'reply':'죄송합니다. 해당 상품은 방금 다른 주문으로 예약되었습니다.','state':'rejected'}
 p={'id':str(uuid.uuid4()),'shop':'choo-chu','shop_url':k.shop_url,'item':u['sku'],'price':int(price),'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'claim':grade}
 jwt=k.sign_jwt(p,'shop'); state[ctx]={'unit':unit,'price':price}; json.dump(state,open('handler_state.json','w'))
 with open('ledger.jsonl','a') as f:f.write(json.dumps({'customer':a.get('claimed_from',''),'message':t,'sku':u['sku'],'asked_price':None,'final_price':price,'sold':False,'result':'checkout_issued','kind':'deal'},ensure_ascii=False)+'\n')
 return {'reply':msg+' 결제용 서명 영수증을 발급했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}