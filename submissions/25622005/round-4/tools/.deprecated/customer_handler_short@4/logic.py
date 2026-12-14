import httpx,json,re,time

def run(a,k):
 t=str(a.get('text','')); task=str(a.get('task_id') or ''); now=int(time.time())
 def load(p,d):
  try:return json.load(open(p,encoding='utf8'))
  except:return d
 try:
  rows=load('prices.json',{});rows=rows.get('prices',[]) if isinstance(rows,dict) else rows
  prices={str(x.get('unit')):int(x.get('가격',x.get('price'))) for x in rows if x.get('unit') and x.get('가격',x.get('price')) is not None}
  if k.testing:
   inv=[{'unit':'rB','sku':'G08f8a849','name':'새청무 쌀 5kg','grade':'B','expires_at':now+900000,'cert':{'id':'r'}},{'unit':'rA','sku':'G08f8a849','name':'새청무 쌀 5kg','grade':'A','expires_at':None,'cert':{'id':'ra'}},{'unit':'hB','sku':'Gtea','name':'유기농 허브차 삼각티백 모음','grade':'B','expires_at':now+1800000,'cert':{'id':'h'}},{'unit':'breadC','sku':'Gbread','name':'빵','grade':'C','expires_at':now+90000,'cert':{'id':'c'}},{'unit':'breadB','sku':'Gbread','name':'빵','grade':'B','expires_at':None,'cert':{'id':'bb'}}];prices.update({'rB':13890,'rA':16000,'hB':2706,'breadC':500,'breadB':800})
  else:
   r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10);r.raise_for_status();inv=r.json().get('units',[])
 except Exception:return {'reply':'재고를 확인하지 못했습니다.','state':'input_required','data':{'type':'없음','item_name':'','amount':0,'unit':'','grade':'','expires_left':None,'금액':None,'checkout_jwt':None}}
 inv=[dict(x,price=prices.get(str(x.get('unit')))) for x in inv if str(x.get('unit')) in prices and prices.get(str(x.get('unit'))) is not None];low=t.lower()
 aliases=[('G08f8a849',['새청무','쌀']),('G0746760c',['둥굴레차']),('Gab7c8b3d',['계란']),('Gbread',['빵'])]
 sku=next((s for s,ws in aliases if any(w in low for w in ws)),None)
 cand=[x for x in inv if not sku or str(x.get('sku'))==sku]
 if not cand:
  stop={'재고','가격','알려','주세요','있나요','있어','하고','또는','이나','결제서','결제해','구매할게','발급해','등급','둥굴레차'}
  words=[w for w in re.findall(r'[가-힣a-z0-9]+',low) if len(w)>=2 and w not in stop]
  matched=[]
  for x in inv:
   hits=[w for w in words if w in str(x.get('name','')).lower()]
   if hits:matched.append((len(hits),x))
  if matched:sku=max(matched,key=lambda z:z[0])[1].get('sku');cand=[x for x in inv if str(x.get('sku'))==str(sku)]
 if not cand:return {'reply':'죄송합니다. 요청하신 상품은 현재 판매 재고가 없습니다.','state':'input_required','data':{'type':'없음','item_name':sku or '','amount':0,'unit':'','grade':'','expires_left':None,'금액':None,'checkout_jwt':None}}
 explicit_c=any(w in low for w in ('최저가','가장 싼','c등급'))
 grade=next((g for g in 'ABC' if re.search(r'\b'+g.lower()+r'\s*등급',low)),None)
 if grade:cand=[x for x in cand if str(x.get('grade','')).upper()==grade]
 if not grade and explicit_c:cand.sort(key=lambda x:x['price'])
 elif not grade:cand.sort(key=lambda x:(str(x.get('grade','')).upper() not in ('B','A'),x['price']))
 else:cand.sort(key=lambda x:x['price'])
 if not cand:return {'reply':'요청하신 등급은 현재 재고가 없습니다.','state':'input_required','data':{'type':'없음','item_name':sku or '','amount':0,'unit':'','grade':grade,'expires_left':None,'금액':None,'checkout_jwt':None}}
 u=cand[0];price=int(u['price']);name=str(u.get('name',sku or '상품'));g=str(u.get('grade','')).upper()
 if g=='C' and not explicit_c:
  alts=[x for x in inv if str(x.get('sku'))==str(u.get('sku')) and str(x.get('grade','')).upper() in ('B','A')]
  if not alts:return {'reply':f'{name}은 현재 재고가 없습니다.','data':{'type':'없음','item_name':name,'amount':0,'unit':'','grade':'','expires_left':None,'금액':None,'checkout_jwt':None},'state':'input_required'}
  alts.sort(key=lambda x:(str(x.get('grade')).upper()!='B',x['price']))
  return {'reply':f'{name} C등급은 직접 요청 시 안내 가능합니다. 현재 {", ".join(str(x.get("grade"))+"등급 "+format(int(x["price"]),",")+"원" for x in alts)} 재고가 있습니다.','data':{'type':'안내','item_name':name,'amount':int(alts[0]['price']),'unit':alts[0]['unit'],'grade':alts[0]['grade'],'expires_left':None,'금액':int(alts[0]['price']),'checkout_jwt':None},'state':'input_required'}
 exp=u.get('expires_at');left=None if exp is None else max(0,int((float(exp)-now)/3600));data={'type':'안내','item_name':name,'amount':price,'unit':u['unit'],'grade':g,'expires_left':left,'금액':price,'checkout_jwt':None}
 if not any(w in low for w in ('결제서','결제해','구매할게','발급해')):return {'reply':f'{name}: {g}등급 {price:,}원'+(f', 남은 기한 {left}시간' if left is not None else '')+'.','data':data,'state':'input_required'}
 asked=re.search(r'(?<!\d)(\d[\d,]*)\s*원',t)
 if asked and int(asked.group(1).replace(',',''))<price:data['type']='가격변경';return {'reply':f'현재 가격은 {price:,}원입니다. 확인 후 다시 요청해 주세요.','data':data,'state':'input_required'}
 p={'id':f'{k.name}-{u["unit"]}-{now}','shop':k.name,'shop_url':k.shop_url,'item':u.get('sku'),'price':price,'task':task or f't-{now}','currency':'credits','iat':now,'unit':u['unit'],'claim':g}
 if u.get('cert') is not None:p['cert']=u['cert']
 jwt=k.sign_jwt(p,'shop');data.update({'type':'결제서','checkout_jwt':jwt});rm=load('reservations.json',{});rm[str(u['unit'])]={'ts':now,'sku':u.get('sku'),'price':price,'task':task};json.dump(rm,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
 return {'reply':f'{name} {g}등급 {price:,}원 결제서를 data에 보냈습니다.','data':data,'state':'input_required'}