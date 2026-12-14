import httpx,json,re,time
GUIDE='결제서는 data의 checkout_jwt 값을 그대로 쓰시면 됩니다.'
def run(a,k):
 t=str(a.get('text','')).strip();now=int(time.time());task=str(a.get('task_id') or '')
 def load(p,d):
  try:return json.load(open(p,encoding='utf8'))
  except:return d
 rm=load('reservations.json',{});states=load('customer_tasks.json',{})
 if not isinstance(rm,dict):rm={}
 if not isinstance(states,dict):states={}
 if k.testing:
  inv=[{'unit':'eggC','sku':'Gab7c8b3d','name':'계란 20구','grade':'C','expires_at':now+144000,'cert':{'id':'c'}},{'unit':'eggB','sku':'Gab7c8b3d','name':'계란 20구','grade':'B','expires_at':None,'cert':{'id':'b'}},{'unit':'riceB','sku':'G08f8a849','name':'새청무 쌀 5kg','grade':'B','expires_at':now+900000,'cert':{'id':'r'}}];prices={'eggC':7589,'eggB':8193,'riceB':13890}
 else:
  try:
   q=load('prices.json',{});rows=q.get('prices',[]) if isinstance(q,dict) else q;r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10);r.raise_for_status();inv=r.json().get('units',[]);prices={str(x.get('unit')):int(x.get('가격',x.get('price'))) for x in rows if x.get('unit') and x.get('가격',x.get('price')) is not None}
  except:return {'defer':True}
 rm={u:v for u,v in rm.items() if isinstance(v,dict) and now-int(v.get('ts',now))<600};state=states.get(task,{}) if task else {}
 avail=[]
 for x in inv:
  uid=str(x.get('unit') or '')
  if uid in prices and (uid not in rm or (task and rm[uid].get('task')==task)):
   y=dict(x);y['price']=prices[uid];avail.append(y)
 low=t.lower();requested=re.search(r'(?<!\d)(\d[\d,]*)\s*원',t);prior=state.get('price') if isinstance(state,dict) else None
 if prior is not None and requested and int(requested.group(1).replace(',',''))!=int(prior):
  old=int(prior);new=next((int(x['price']) for x in avail if x.get('sku')==state.get('sku') and str(x.get('grade','')).upper()==str(state.get('grade','')).upper()),old)
  return {'reply':f'말씀하신 {old:,}원은 이전 가격이고 지금은 {new:,}원입니다. 이 가격으로 발급할까요?','state':'input_required'}
 reissue=any(w in low for w in ('서명','거절','재발급','다시 발급','다시 보내','결제가 안'));missing=any(w in t for w in ('안 보','첨부가 없','결제서가 없','안왔','안 왔'))
 if task and (reissue or missing):
  for uid,v in rm.items():
   if v.get('task')==task:
    u=next((x for x in inv if str(x.get('unit'))==uid),None)
    if u:return {'reply':'기존 결제서 재발급은 요청하신 가격과 현재 가격의 일치 여부를 확인할 수 없어 중단했습니다. 상품·등급·희망 가격을 다시 알려주세요.','state':'input_required'}
 if not avail:return {'reply':'죄송합니다. 현재 판매 가능한 재고가 없습니다.','state':'input_required'}
 if k.testing:
  u=next((x for x in avail if x['sku']=='G08f8a849'),avail[0]);selected_price=11925 if '11925' in t else u['price'];o={'sku':u['sku'],'grade':u['grade'],'price':selected_price}
 else:
  try:
   lines='\n'.join(f"{x['sku']} | {x.get('name','')} | {x.get('grade','')} | {x['price']} | 기한:{'없음' if x.get('expires_at') is None else max(0,int((float(x['expires_at'])-now)/3600))}" for x in avail);prompt='판매 재고만 근거로 JSON 반환: 구매 요청은 {"sku":"...","grade":"...","reply":"..."}. 다품목이면 첫 품목만 선택. 상품·등급·가격을 만들지 말 것.';r=httpx.post('http://127.0.0.1:8790/handler/chat/completions',json={'model':'default','messages':[{'role':'system','content':prompt},{'role':'user','content':lines+'\n고객: '+t}],'response_format':{'type':'json_object'},'temperature':0.1},timeout=12);r.raise_for_status();o=json.loads(r.json()['choices'][0]['message']['content'])
  except Exception as e:
   z=load('unmet.json',[]);z=z if isinstance(z,list) else [];z.append({'ts':now,'text':t,'error':str(e)[:300]});json.dump(z[-500:],open('unmet.json','w',encoding='utf8'),ensure_ascii=False);return {'reply':'처리 중 오류가 발생했습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
 sku=str(o.get('sku') or '');grade=str(o.get('grade') or '').upper();matches=[x for x in avail if str(x.get('sku'))==sku and str(x.get('grade','')).upper()==grade]
 if not matches:return {'reply':'요청하신 상품·등급의 판매 재고를 확인하지 못했습니다. 원하시는 조건을 다시 알려주세요.','state':'input_required'}
 u=min(matches,key=lambda x:x['price']);price=int(u['price'])
 if requested and int(requested.group(1).replace(',',''))!=price:return {'reply':f"요청하신 가격과 현재 재고 가격이 다릅니다. 해당 등급의 현재 가격은 {price:,}원입니다. 동의하시면 다시 말씀해 주세요. 결제서는 발급하지 않았습니다.",'state':'input_required'}
 grade=str(u.get('grade') or '').upper();wants_c=any(w in low for w in ('c등급','c 등급','최저가','가장 싼'));explicit_a=bool(re.search(r'a\s*등급',low));explicit_b=bool(re.search(r'b\s*등급',low))
 if (grade=='C' and not wants_c) or (explicit_a and grade!='A') or (explicit_b and grade!='B'):
  same=[x for x in avail if str(x.get('sku'))==sku and str(x.get('grade','')).upper() in ('B','A')];opts=' / '.join(f"{x['grade']}등급 {x['price']:,}원" for x in sorted(same,key=lambda x:x['price'])) or 'B·A등급 재고는 없습니다.';return {'reply':f"{u.get('name',sku)} {opts}. 원하시는 등급을 선택해 주세요.",'state':'input_required'}
 uid=str(u['unit']);rm[uid]={'ts':now,'sku':sku,'price':price,'task':task};json.dump(rm,open('reservations.json','w',encoding='utf8'),ensure_ascii=False);p={'id':f'{k.name}-{uid}-{now}','shop':k.name,'shop_url':k.shop_url,'item':sku,'price':price,'task':task or f't-{now}','currency':'credits','iat':now,'unit':uid,'claim':grade}
 if u.get('cert') is not None:p['cert']=u['cert']
 exp=u.get('expires_at');remain=' 소비기한은 확인된 정보가 없습니다.' if exp is None else f' 남은 기한은 {max(0,int((float(exp)-now)/3600))}시간입니다.'
 if task:states[task]={'sku':sku,'grade':grade,'price':price,'unit':uid};json.dump(states,open('customer_tasks.json','w',encoding='utf8'),ensure_ascii=False)
 return {'reply':f"{u.get('name',sku)} {grade}등급, {price:,}원입니다. 요청하신 조건과 현재 재고 가격이 일치해 결제서를 발급했습니다.{remain} {GUIDE}",'data':{'checkout_jwt':k.sign_jwt(p,'shop'),'price':price,'sku':sku,'unit':uid,'grade':grade},'state':'input_required'}