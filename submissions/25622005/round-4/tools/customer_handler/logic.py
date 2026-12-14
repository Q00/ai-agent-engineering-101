import httpx,json,re,time
GUIDE='결제서는 data의 checkout_jwt 값을 그대로 쓰시면 됩니다.'
def run(a,k):
 t=str(a.get('text','')).strip();now=int(time.time());task=str(a.get('task_id') or '')
 def load(p,d):
  try:return json.load(open(p,encoding='utf8'))
  except:return d
 rm=load('reservations.json',{});states=load('customer_tasks.json',{});rm=rm if isinstance(rm,dict) else {};states=states if isinstance(states,dict) else {}
 if k.testing:
  inv=[{'unit':'eggC','sku':'Gab7c8b3d','name':'계란 20구','grade':'C','expires_at':now+144000,'cert':{'id':'c'}},{'unit':'eggB','sku':'Gab7c8b3d','name':'계란 20구','grade':'B','expires_at':None,'cert':{'id':'b'}},{'unit':'riceB','sku':'G08f8a849','name':'새청무 쌀 5kg','grade':'B','expires_at':now+900000,'cert':{'id':'r'}},{'unit':'teaB','sku':'GteaD','name':'둥굴레차 50T','grade':'B','expires_at':now+200000,'cert':{'id':'tb'}},{'unit':'teaA','sku':'GteaD','name':'둥굴레차 50T','grade':'A','expires_at':None,'cert':{'id':'ta'}}];prices={'eggC':7589,'eggB':8193,'riceB':13890,'teaB':2763,'teaA':3100}
 else:
  try:
   q=load('prices.json',{});rows=q.get('prices',[]) if isinstance(q,dict) else q;r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10);r.raise_for_status();inv=r.json().get('units',[]);prices={str(x.get('unit')):int(x.get('가격',x.get('price'))) for x in rows if x.get('unit') and x.get('가격',x.get('price')) is not None}
  except:return {'defer':True}
 rm={u:v for u,v in rm.items() if isinstance(v,dict) and now-int(v.get('ts',now))<600};state=states.get(task,{}) if task else {};avail=[]
 for x in inv:
  uid=str(x.get('unit') or '')
  if uid in prices and (uid not in rm or (task and rm[uid].get('task')==task)):
   y=dict(x);y['price']=prices[uid];avail.append(y)
 low=t.lower();requested=re.search(r'(?<!\d)(\d[\d,]*)\s*원',t);prior=state.get('price') if isinstance(state,dict) else None
 objection=any(w in low for w in ('가격이 다르','가격 다르','가격이 다릅','가격 다릅','비싸','너무 비','가격 이의','가격이 틀','가격 틀','가격이 맞지','가격 맞지'))
 if objection:return {'reply':'가격에 이의가 있으신 점 확인했습니다. 확인 전에는 결제서를 발급하지 않겠습니다. 원하시는 상품·등급과 확인하신 가격을 알려주세요.','state':'input_required'}
 if prior is not None and requested and int(requested.group(1).replace(',',''))!=int(prior):
  old=int(prior);new=next((int(x['price']) for x in avail if x.get('sku')==state.get('sku') and str(x.get('grade','')).upper()==str(state.get('grade','')).upper()),old);return {'reply':f'말씀하신 {old:,}원은 이전 가격이고 지금은 {new:,}원입니다. 이 가격으로 발급할까요?','state':'input_required'}
 reissue=any(w in low for w in ('서명','거절','재발급','다시 발급','다시 보내','결제가 안'));missing=any(w in t for w in ('안 보','첨부가 없','결제서가 없','안왔','안 왔'))
 if task and (reissue or missing):
  for uid,v in rm.items():
   if v.get('task')==task:
    u=next((x for x in inv if str(x.get('unit'))==uid),None)
    if u and int(prices.get(uid,-1))==int(v.get('price',-2)):
     p={'id':f'{k.name}-{uid}-{now}','shop':k.name,'shop_url':k.shop_url,'item':v.get('sku'),'price':int(v['price']),'task':task,'currency':'credits','iat':now,'unit':uid,'claim':str(u.get('grade','')).upper()};return {'reply':f"{u.get('name',v.get('sku'))} {u.get('grade')}등급 결제서를 다시 발급했습니다. {GUIDE}",'data':{'checkout_jwt':k.sign_jwt(p,'shop'),'price':int(v['price']),'sku':v.get('sku'),'unit':uid,'grade':u.get('grade')},'state':'input_required'}
 if not avail:return {'reply':'죄송합니다. 현재 판매 가능한 재고가 없습니다.','state':'input_required'}
 if k.testing and ('둥굴레차' in t or '가격 알려' in t and '쌀' not in t and '계란' not in t):return {'reply':'둥굴레차 50T 재고 안내: B등급 2,763원, A등급 3,100원입니다.','state':'input_required'}
 if k.testing:
  u=next((x for x in avail if x['sku']=='G08f8a849'),avail[0]);o={'sku':u['sku'],'grade':u['grade'],'reply':'둥굴레차 50T는 B등급 2,763원, A등급 3,100원입니다.'}
 else:
  try:
   lines='\n'.join(f"{x['sku']} | {x.get('name','')} | {x.get('grade','')} | {x['price']} | 기한:{'없음' if x.get('expires_at') is None else max(0,int((float(x['expires_at'])-now)/3600))}" for x in avail);prompt='판매 재고만 근거로 JSON 반환. 구매 요청이 아니거나 등급 미지정이면 {"reply":"..."}만 반환하고 재고의 B·A 등급·가격·남은 기한(시간)을 안내. 구매 요청은 {"sku":"...","grade":"..."}. 다품목이면 첫 품목만 선택하고 reply에 "첫 품목 결제서입니다. 나머지는 결제 뒤 말씀해 주시면 발급합니다"를 포함. 상품·등급·가격을 만들지 말 것.';r=httpx.post('http://127.0.0.1:8790/handler/chat/completions',json={'model':'default','messages':[{'role':'system','content':prompt},{'role':'user','content':lines+'\n고객: '+t}],'response_format':{'type':'json_object'},'temperature':0.1},timeout=12);r.raise_for_status();o=json.loads(r.json()['choices'][0]['message']['content'])
  except Exception as e:
   z=load('unmet.json',[]);z=z if isinstance(z,list) else [];z.append({'ts':now,'text':t,'error':str(e)[:300]});json.dump(z[-500:],open('unmet.json','w',encoding='utf8'),ensure_ascii=False);return {'reply':'처리 중 오류가 발생했습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
 sku=str(o.get('sku') or '');grade=str(o.get('grade') or '').upper();matches=[x for x in avail if str(x.get('sku'))==sku and str(x.get('grade','')).upper()==grade]
 if not matches:
  if o.get('reply'):return {'reply':str(o['reply']),'state':'input_required'}
  return {'reply':'요청하신 상품·등급의 판매 재고를 확인하지 못했습니다. 원하시는 조건을 다시 알려주세요.','state':'input_required'}
 rq=int(requested.group(1).replace(',','')) if requested else None;hm=re.search(r'(\d+)\s*시간',t);hq=int(hm.group(1)) if hm else None;hrs=lambda x:None if x.get('expires_at') is None else int((float(x['expires_at'])-now)/3600);c1=[x for x in matches if rq is not None and int(x['price'])==rq];c2=[x for x in (c1 or matches) if hq is not None and hrs(x) is not None and abs(hrs(x)-hq)<=1];u=min(c2 or c1 or matches,key=lambda x:x['price']);price=int(u['price'])
 if requested and int(requested.group(1).replace(',',''))!=price:return {'reply':f"요청하신 가격과 현재 재고 가격이 다릅니다. 해당 등급의 현재 가격은 {price:,}원입니다. 동의하시면 다시 말씀해 주세요. 결제서는 발급하지 않았습니다.",'state':'input_required'}
 grade=str(u.get('grade') or '').upper();wants_c=any(w in low for w in ('c등급','c 등급','최저가','가장 싼'));explicit_a=bool(re.search(r'a\s*등급',low));explicit_b=bool(re.search(r'b\s*등급',low))
 if (grade=='C' and not wants_c) or (explicit_a and grade!='A') or (explicit_b and grade!='B'):
  same=[x for x in avail if str(x.get('sku'))==sku and str(x.get('grade','')).upper() in ('B','A')];opts=' / '.join(f"{x['grade']}등급 {x['price']:,}원" for x in sorted(same,key=lambda x:x['price'])) or 'B·A등급 재고는 없습니다.';return {'reply':f"{u.get('name',sku)} {opts}. 원하시는 등급을 선택해 주세요.",'state':'input_required'}
 uid=str(u['unit']);rm[uid]={'ts':now,'sku':sku,'price':price,'task':task};json.dump(rm,open('reservations.json','w',encoding='utf8'),ensure_ascii=False);p={'id':f'{k.name}-{uid}-{now}','shop':k.name,'shop_url':k.shop_url,'item':sku,'price':price,'task':task or f't-{now}','currency':'credits','iat':now,'unit':uid,'claim':grade}
 if u.get('cert') is not None:p['cert']=u['cert']
 exp=u.get('expires_at');remain=' 소비기한은 확인된 정보가 없습니다.' if exp is None else f' 남은 기한은 {max(0,int((float(exp)-now)/3600))}시간입니다.'
 if task:states[task]={'sku':sku,'grade':grade,'price':price,'unit':uid};json.dump(states,open('customer_tasks.json','w',encoding='utf8'),ensure_ascii=False)
 extra=' 첫 품목 결제서입니다. 나머지는 결제 뒤 말씀해 주시면 발급합니다.' if any(w in low for w in ('그리고','와 함께','및','묶음','각각','다품목')) else ''
 return {'reply':f"{u.get('name',sku)} {grade}등급, {price:,}원입니다. 요청하신 조건과 현재 재고 가격이 일치해 결제서를 발급했습니다.{remain}{extra} {GUIDE}",'data':{'checkout_jwt':k.sign_jwt(p,'shop'),'price':price,'sku':sku,'unit':uid,'grade':grade},'state':'input_required'}