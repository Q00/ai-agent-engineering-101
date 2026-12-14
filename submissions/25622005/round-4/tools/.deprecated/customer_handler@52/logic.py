import httpx,json,re,time
GUIDE='결제서는 data의 checkout_jwt 값을 한 글자도 바꾸지 말고 그대로 쓰시면 됩니다. 서명 지갑은 0x9fb3E5C237Af1B3E440255Fba23B06E28e547264이며, /api/shops의 soonyshop pubkey와 같습니다.'
def run(a,k):
 t=str(a.get('text','')).strip(); now=int(time.time()); task=str(a.get('task_id') or '')
 try: rm=json.load(open('reservations.json',encoding='utf8')); rm=rm if isinstance(rm,dict) else {}
 except: rm={}
 if k.testing:
  inv=[{'unit':'egg1','sku':'Gab7c8b3d','name':'한계란 난각번호 1번 계란 무항생제 유정란 20구','grade':'C','expires_at':now+144000,'cert':{'id':'eggcert'}}]; prices={'egg1':2912}
 else:
  try:
   q=json.load(open('prices.json',encoding='utf8')); rows=q.get('prices',[]) if isinstance(q,dict) else q
   r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10);r.raise_for_status();inv=r.json().get('units',[])
   prices={str(x.get('unit')):int(x.get('가격',x.get('price'))) for x in rows if x.get('unit') and x.get('가격',x.get('price')) is not None}
  except:return {'defer':True}
 def issue(u,price,msg):
  uid=str(u['unit']); rm[uid]={'ts':now,'sku':u['sku'],'price':price,'task':task};json.dump(rm,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
  p={'id':f'{k.name}-{uid}-{now}','shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':price,'task':task or f't-{now}','currency':'credits','iat':now,'unit':uid,'claim':str(u.get('grade') or '')}
  if u.get('cert') is not None:p['cert']=u['cert']
  reply=f'{msg} 실제 결제서 등급은 {u.get("grade","")}등급입니다. {GUIDE}'
  return {'reply':reply,'data':{'checkout_jwt':k.sign_jwt(p,'shop'),'price':price,'sku':u['sku'],'unit':uid,'grade':u.get('grade','')},'state':'input_required'}
 reissue=any(x in t.lower() for x in ('서명이 맞지','서명 오류','서명 거절','거절됐다','거절되었다','유효하지 않','새로 발급','다시 발급','재발급','다시 보내'))
 if task and reissue:
  for uid,v in rm.items():
   if isinstance(v,dict) and str(v.get('task') or '')==task:
    u=next((x for x in inv if str(x.get('unit'))==str(uid)),None)
    if u:return issue(u,int(prices.get(str(uid),v.get('price'))),'요청하신 예약 상품 결제서를 다시 발급했습니다.')
 avail=[]
 for u in inv:
  uid=str(u.get('unit') or '')
  if uid and uid not in rm and uid in prices:
   v=dict(u);v['price']=prices[uid];avail.append(v)
 if not avail:return {'reply':'죄송합니다, 현재 판매 가능한 재고가 없습니다.','state':'input_required'}
 if k.testing:
  u=avail[0];return issue(u,u['price'],'계란 결제서를 발급해 드렸습니다.')
 try:
  lines='\n'.join(f"{u.get('sku')} | {u.get('name','')} | {u.get('grade','')} | {u['price']}" for u in avail)
  prompt='재고에 있는 상품만 안내. 상품을 구매하려는 요청이면 JSON {"sku":"...","reply":"..."}. 그렇지 않으면 JSON {"reply":"..."}.'
  r=httpx.post('http://127.0.0.1:8790/handler/chat/completions',json={'model':'default','messages':[{'role':'system','content':prompt},{'role':'user','content':lines+'\n고객: '+t}],'response_format':{'type':'json_object'},'temperature':0.1},timeout=12);r.raise_for_status();o=json.loads(r.json()['choices'][0]['message']['content'])
  u=next((x for x in avail if str(x.get('sku'))==str(o.get('sku'))),None)
  if u:return issue(u,u['price'],str(o.get('reply') or '결제서를 발급했습니다.'))
  return {'reply':str(o.get('reply') or '원하시는 품목을 알려주시면 확인해 드리겠습니다.'),'state':'input_required'}
 except:return {'defer':True}
