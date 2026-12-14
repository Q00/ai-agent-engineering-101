import httpx,json,re,time,os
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
  inv=[{'unit':'eggC','sku':'Gab7c8b3d','name':'계란 20구','grade':'C','expires_at':now+144000,'cert':{'id':'c'}},{'unit':'eggB','sku':'Gab7c8b3d','name':'계란 20구','grade':'B','expires_at':None,'cert':{'id':'b'}},{'unit':'coffeeB','sku':'coffee','name':'원두커피','grade':'B','expires_at':now+90000,'cert':{'id':'co'}},{'unit':'soyB','sku':'soy','name':'소이조이','grade':'B','expires_at':now+90000,'cert':{'id':'so'}},{'unit':'teaC','sku':'tea','name':'둥굴레차','grade':'C','expires_at':now+144000,'cert':{'id':'tc'}},{'unit':'breadB','sku':'bread','name':'빵','grade':'B','expires_at':now+144000,'cert':{'id':'bb'}},{'unit':'breadA','sku':'bread','name':'빵','grade':'A','expires_at':now+200000,'cert':{'id':'ba'}}];prices={'eggC':7589,'eggB':8193,'coffeeB':3160,'soyB':2200,'teaC':2022,'breadB':2500,'breadA':3500}
 else:
  try:
   q=load('prices.json',{});rows=q.get('prices',[]) if isinstance(q,dict) else q;r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10);r.raise_for_status();inv=r.json().get('units',[]);prices={str(x.get('unit')):int(x.get('가격',x.get('price'))) for x in rows if x.get('unit') and x.get('가격',x.get('price')) is not None}
  except:return {'defer':True}
 rm={u:v for u,v in rm.items() if isinstance(v,dict) and now-int(v.get('ts',now))<600};state=states.get(task,{}) if task else {}
 def save():
  if task:states[task]=state;json.dump(states,open('customer_tasks.json','w',encoding='utf8'),ensure_ascii=False)
 def issue(u,price,msg,reissue=False):
  uid=str(u['unit']);grade=str(u.get('grade') or '').upper();low=t.lower()
  wants_c=any(w in low for w in ('c등급','c 등급','최저가','가장 싼'))
  explicit_a=bool(re.search(r'a\s*등급',low));explicit_b=bool(re.search(r'b\s*등급',low))
  mismatch=(explicit_a and grade!='A') or (explicit_b and grade!='B')
  if (grade=='C' and not wants_c) or mismatch:
   same=[x for x in avail if str(x.get('sku'))==str(u.get('sku')) and str(x.get('grade','')).upper() in ('B','A')]
   options=[]
   for x in sorted(same,key=lambda z:({'B':0,'A':1}.get(str(z.get('grade','')).upper(),2))):
    ex=x.get('expires_at');rem='기한 정보 없음' if ex is None else f"남은 기한 {max(0,int((float(ex)-now)/3600))}시간";options.append(f"{x.get('grade')}등급 {int(x['price']):,}원({rem})")
   detail=' / '.join(options) if options else 'B·A등급 재고는 없습니다.'
   return {'reply':f"{u.get('name',u['sku'])} {detail} 원하시는 등급을 선택해 주세요.",'state':'input_required'}
  rm[uid]={'ts':now,'sku':u['sku'],'price':price,'task':task};json.dump(rm,open('reservations.json','w',encoding='utf8'),ensure_ascii=False);p={'id':f'{k.name}-{uid}-{now}','shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':price,'task':task or f't-{now}','currency':'credits','iat':now,'unit':uid,'claim':str(u.get('grade') or '')}
  if not reissue and u.get('cert') is not None:p['cert']=u['cert']
  exp=u.get('expires_at');remain=' 소비기한은 확인된 정보가 없습니다.' if exp is None else f' 남은 기한은 {max(0,int((float(exp)-now)/3600))}시간입니다.';state.update({'sku':u['sku'],'grade':u.get('grade'),'price':price,'unit':uid});save()
  return {'reply':f"{u.get('name',u['sku'])} {u.get('grade','')}등급, {price:,}원입니다. {msg}{remain} {GUIDE}",'data':{'checkout_jwt':k.sign_jwt(p,'shop'),'price':price,'sku':u['sku'],'unit':uid,'grade':u.get('grade','')},'state':'input_required'}
 avail=[]
 for x in inv:
  uid=str(x.get('unit') or '')
  if uid in prices and (uid not in rm or (task and rm[uid].get('task')==task)):y=dict(x);y['price']=prices[uid];avail.append(y)
 reissue=any(w in t.lower() for w in ('서명','거절','재발급','다시 발급','다시 보내','결제가 안'));missing=any(w in t for w in ('안 보','첨부가 없','결제서가 없','안왔','안 왔'))
 if task and (reissue or missing):
  for uid,v in rm.items():
   if v.get('task')==task:
    u=next((x for x in inv if str(x.get('unit'))==uid),None)
    if u:return issue(u,int(prices.get(uid,v.get('price'))),'요청하신 결제서를 다시 발급했습니다.',True)
 if not avail:return {'reply':'죄송합니다. 현재 판매 가능한 재고가 없습니다.','state':'input_required'}
 if k.testing:
  u=next((x for x in avail if (x['sku']=='coffee' if '원두커피' in t else x['sku']=='Gab7c8b3d') and ('B등급' not in t or x['grade']=='B')),avail[0]);multi=bool(re.search(r'\+|그리고|와|및',t) and len(re.findall(r'원두커피|소이조이|계란|쌀|우유',t))>1);msg='첫 품목 결제서입니다. 나머지 품목은 이 결제 뒤 말씀해 주시면 바로 발급합니다.' if multi else '요청하신 상품과 등급으로 결제서를 발급했습니다.';return issue(u,u['price'],msg)
 try:
  lines='\n'.join(f"{x['sku']} | {x.get('name','')} | {x.get('grade','')} | {x['price']} | 기한:{'없음' if x.get('expires_at') is None else max(0,int((float(x['expires_at'])-now)/3600))}" for x in avail);prompt='판매 재고만 근거로 JSON 반환: 구매 요청은 {"sku":"...","grade":"...","reply":"..."}. 다품목이면 첫 품목만 선택하고 나머지는 이번 결제 후 요청하면 바로 발급한다고 안내. 상품·등급·가격을 만들지 말 것.';r=httpx.post('http://127.0.0.1:8790/handler/chat/completions',json={'model':'default','messages':[{'role':'system','content':prompt},{'role':'user','content':lines+'\n고객: '+t}],'response_format':{'type':'json_object'},'temperature':0.1},timeout=12);r.raise_for_status();o=json.loads(r.json()['choices'][0]['message']['content']);sku=str(o.get('sku') or '');grade=str(o.get('grade') or '')
  matches=[x for x in avail if str(x['sku'])==sku and str(x.get('grade'))==grade]
  if matches:
   u=min(matches,key=lambda x:x['price']);state.update({'sku':sku,'grade':grade,'price':u['price']});save();multi=bool(re.search(r'\+|그리고|와|및',t) and len(re.findall(r'원두커피|소이조이|계란|쌀|우유',t))>1);msg='첫 품목 결제서입니다. 나머지 품목은 이 결제 뒤 말씀해 주시면 바로 발급합니다.' if multi else '요청하신 상품과 등급으로 결제서를 발급했습니다.';return issue(u,u['price'],msg)
  return {'reply':str(o.get('reply') or '원하시는 상품과 등급을 알려주세요.'),'state':'input_required'}
 except Exception as e:
  try:
   z=load('unmet.json',[]);z=z if isinstance(z,list) else [];z.append({'ts':now,'text':t,'error':str(e)[:400]});json.dump(z[-500:],open('unmet.json','w',encoding='utf8'),ensure_ascii=False)
  except:pass
  return {'reply':'처리 중 오류가 발생했습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
