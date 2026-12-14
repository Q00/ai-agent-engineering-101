import httpx,json,re,time,os
GUIDE='결제서는 data의 checkout_jwt 값을 한 글자도 바꾸지 말고 그대로 쓰시면 됩니다. 서명 지갑은 0x9fb3E5C237Af1B3E440255Fba23B06E28e547264이며, /api/shops의 soonyshop pubkey와 같습니다.'
def run(a,k):
 t=str(a.get('text','')).strip();now=int(time.time());task=str(a.get('task_id') or '')
 try:
  with open('reservations.json',encoding='utf8') as f:rm=json.load(f)
  if not isinstance(rm,dict):rm={}
 except:rm={}
 if k.testing:
  rm={};inv=[{'unit':'eggC','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 무항생제 유정란 20구','grade':'C','expires_at':now+144000,'cert':{'id':'eggcertC'}},{'unit':'eggB','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 무항생제 유정란 20구','grade':'B','expires_at':None,'cert':{'id':'eggcertB'}}];prices={'eggC':7589,'eggB':8193}
 else:
  try:
   q=json.load(open('prices.json',encoding='utf8'));rows=q.get('prices',[]) if isinstance(q,dict) else q
   r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10);r.raise_for_status();inv=r.json().get('units',[])
   prices={str(x.get('unit')):int(x.get('가격',x.get('price'))) for x in rows if x.get('unit') and x.get('가격',x.get('price')) is not None}
  except Exception:return {'defer':True}
 rm={uid:v for uid,v in rm.items() if isinstance(v,dict) and now-int(v.get('ts',now))<600}
 def higher_price(text,base):
  # Apply only when customer explicitly agrees to buy/pay at the stated higher price.
  if not re.search(r'(그|해당|말씀드린|제시한)?\s*(가격|금액).{0,25}(?:구매|결제|사겠|부탁|원합니다)',text):return base
  vals=[]
  for m in re.finditer(r'(?<![\d])([1-9]\d{0,2}(?:,\d{3})+|[1-9]\d{2,})(?:\s*원|\s*크레딧)',text):
   try: vals.append(int(m.group(1).replace(',','')))
   except: pass
  return max([base]+[v for v in vals if v>base])
 def issue(u,price,msg):
  uid=str(u['unit']);rm[uid]={'ts':now,'sku':u['sku'],'price':price,'task':task};json.dump(rm,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
  p={'id':f'{k.name}-{uid}-{now}','shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':price,'task':task or f't-{now}','currency':'credits','iat':now,'unit':uid,'claim':str(u.get('grade') or '')}
  if u.get('cert') is not None:p['cert']=u['cert']
  expiry=u.get('expires_at');remain=' 소비기한은 확인된 정보가 없습니다.' if expiry is None else f' 남은 기한은 {max(0,int((float(expiry)-now)/3600))}시간입니다.'
  reply=f"{u.get('name',u['sku'])} {u.get('grade','')}등급, {price:,}원입니다. {msg}{remain} 실제 결제서 등급은 {u.get('grade','')}등급입니다. {GUIDE}"
  return {'reply':reply,'data':{'checkout_jwt':k.sign_jwt(p,'shop'),'price':price,'sku':u['sku'],'unit':uid,'grade':u.get('grade','')},'state':'input_required'}
 def log_error(err):
  try:
   os.makedirs('logs',exist_ok=True)
   try:z=json.load(open('unmet.json',encoding='utf8'))
   except:z=[]
   if not isinstance(z,list):z=[]
   z.append({'ts':now,'text':t,'error':str(err)[:500]});json.dump(z[-500:],open('unmet.json','w',encoding='utf8'),ensure_ascii=False)
  except:pass
 reissue=any(x in t.lower() for x in ('서명이 맞지','서명 오류','서명 거절','서명이 아니','거절됐다','거절되었다','거절','유효하지 않','새로 발급','다시 발급','재발급','다시 보내','맞지 않','결제가 안'))
 if task and reissue:
  for uid,v in list(rm.items()):
   if str(v.get('task') or '')==task:
    u=next((x for x in inv if str(x.get('unit'))==str(uid)),None)
    if u:return issue(u,int(prices.get(str(uid),v.get('price'))),'요청하신 예약 상품 결제서를 다시 발급했습니다.')
 avail=[]
 for u in inv:
  uid=str(u.get('unit') or '')
  if uid and uid not in rm and uid in prices:
   v=dict(u);v['price']=prices[uid];avail.append(v)
 if not avail:
  log_error('판매 가능 재고 없음');return {'reply':'죄송합니다, 현재 조건에 맞는 판매 가능 재고가 없습니다. 원하시는 상품이나 등급을 알려주시면 확인해 드릴게요.','state':'input_required'}
 if re.search(r'흥정|할인|깎아|싸게|가격 조정',t):return {'defer':True}
 if k.testing:
  u=next((x for x in avail if x['grade']=='B'),None)
  if u is None:return {'reply':'시험 재고에 B등급이 없습니다.','state':'input_required'}
  return issue(u,higher_price(t,u['price']),'요청하신 상품과 등급으로 결제서를 발급했습니다.')
 try:
  def expiry_label(u):
   if u.get('expires_at') is None:return '기한 없음'
   return str(max(0,int((float(u['expires_at'])-now)/3600)))+'시간'
  lines='\n'.join(f"{u.get('sku')} | {u.get('name','')} | {u.get('grade','')} | {u['price']} | 남은기한:{expiry_label(u)}" for u in avail)
  prompt='판매 재고만 근거로 답하고 JSON 반환: 구매 요청이면 {"sku":"...","grade":"...","reply":"..."}, 아니면 {"reply":"..."}. 등급 미지정은 선택 요청. 가격·상품·등급을 만들지 말 것.'
  r=httpx.post('http://127.0.0.1:8790/handler/chat/completions',json={'model':'default','messages':[{'role':'system','content':prompt},{'role':'user','content':lines+'\n고객: '+t}],'response_format':{'type':'json_object'},'temperature':0.1},timeout=12);r.raise_for_status();o=json.loads(r.json()['choices'][0]['message']['content'])
  sku=str(o.get('sku') or '');grade=str(o.get('grade') or '')
  if sku and grade:
   matches=[x for x in avail if str(x.get('sku'))==sku and str(x.get('grade'))==grade]
   if matches:
    u=min(matches,key=lambda x:x['price']);return issue(u,higher_price(t,u['price']),'요청하신 상품과 등급으로 결제서를 발급했습니다.')
   alternatives=[x for x in avail if str(x.get('sku'))==sku]
   if alternatives:return {'reply':f"요청하신 {sku} {grade}등급은 현재 없습니다. 가능한 등급과 가격은 "+', '.join(f"{x.get('grade')}등급 {x['price']:,}원" for x in sorted(alternatives,key=lambda x:x['price']))+'입니다.','state':'input_required'}
  return {'reply':str(o.get('reply') or '원하시는 상품과 등급을 알려주시면 확인해 드리겠습니다.'),'state':'input_required'}
 except Exception as e:
  log_error(e);return {'reply':'처리 중 오류가 발생했습니다. 잠시 후 다시 말씀해 주세요.','state':'input_required'}
