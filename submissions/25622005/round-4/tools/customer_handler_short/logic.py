import httpx,json,re,time

def run(a,k):
 t=str(a.get('text',''));task=str(a.get('task_id') or '');now=int(time.time())
 def load(p,d):
  try:return json.load(open(p,encoding='utf8'))
  except:return d
 rm={} if k.testing else load('reservations.json',{})
 def D(typ,u,price,jwt=None,left=None):
  return {'type':typ,'item_name':u.get('name',u.get('sku')),'amount':price,'unit':u['unit'],'grade':u.get('grade'),'expires_left':left,'금액':price,'checkout_jwt':jwt}
 rejected=any(s in t.lower() for s in ('서명이 맞지','서명 거절','서명 오류','서명이 틀'))
 if rejected and task:
  found=next(((unit,r) for unit,r in rm.items() if str(r.get('task',''))==task),None)
  if found:
   unit,res=found
   try:
    if k.testing:u={'unit':unit,'sku':res.get('sku'),'name':'새청무 쌀 5kg','grade':'B','price':13890}
    else:
     rr=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10);rr.raise_for_status();u=next((x for x in rr.json().get('units',[]) if str(x.get('unit'))==str(unit)),None)
     if not u:return {'reply':'예약한 재고 단위를 찾을 수 없습니다.','state':'input_required'}
     ps=load('prices.json',{});ps=ps.get('prices',[]) if isinstance(ps,dict) else ps;price=next((int(x.get('가격',x.get('price'))) for x in ps if str(x.get('unit'))==str(unit)),None)
     if price is None:return {'reply':'예약 단위 가격을 확인할 수 없습니다.','state':'input_required'}
     u=dict(u,price=price)
    p={'id':f'{k.name}-{unit}-{now}','shop':k.name,'shop_url':k.shop_url,'item':u.get('sku'),'price':int(res.get('price',u['price'])),'task':task,'currency':'credits','iat':now,'unit':unit,'claim':str(u.get('grade','B'))};jwt=k.sign_jwt(p,'shop');d=D('결제서',u,p['price'],jwt)
    return {'reply':f"{d['item_name']} {d['grade']}등급 {p['price']:,}원 결제서를 다시 보냈습니다.",'data':d,'state':'input_required'}
   except Exception:return {'reply':'재발급에 실패했습니다.','state':'input_required'}
 try:
  ps=load('prices.json',{});ps=ps.get('prices',[]) if isinstance(ps,dict) else ps;pm={str(x.get('unit')):int(x.get('가격',x.get('price'))) for x in ps if x.get('unit') and x.get('가격',x.get('price')) is not None}
  if k.testing:
   inv=[{'unit':'rB','sku':'G08f8a849','name':'새청무 쌀 5kg','grade':'B','expires_at':now+900000,'cert':{'id':'r'}},{'unit':'rA','sku':'G08f8a849','name':'새청무 쌀 5kg','grade':'A','expires_at':None,'cert':{'id':'ra'}},{'unit':'hB','sku':'Gtea','name':'유기농 허브차','grade':'B','expires_at':now+1800000,'cert':{'id':'h'}},{'unit':'breadC','sku':'Gbread','name':'단팥빵','grade':'C','expires_at':now+90000,'cert':{'id':'c'}},{'unit':'breadB','sku':'Gbread','name':'단팥빵','grade':'B','expires_at':None,'cert':{'id':'bb'}}];pm.update({'rB':13890,'rA':16000,'hB':2706,'breadC':500,'breadB':800})
  else:
   rr=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10);rr.raise_for_status();inv=rr.json().get('units',[])
 except Exception:return {'reply':'재고를 확인하지 못했습니다.','state':'input_required'}
 inv=[dict(x,price=pm.get(str(x.get('unit')))) for x in inv if pm.get(str(x.get('unit'))) is not None]
 if not k.testing:inv=[x for x in inv if not any(str(unit)==str(x.get('unit')) and now-int(r.get('ts',0))<=600 and now>=int(r.get('ts',0)) and str(r.get('task',''))!=task for unit,r in rm.items())]
 low=t.lower();stop=set('재고 가격 알려 알려줘 알려주세요 주세요 있나요 있어 있습니까 있나 결제서 결제해 등급 구매 구매할게 발급해 하고 또는 이나 5kg 이 가 은 는 을 를 도 랑 이랑'.split());words=[w for w in re.findall(r'[가-힣a-z0-9]+',low) if w not in stop];scores={}
 for x in inv:
  names=re.findall(r'[가-힣a-z0-9]+',str(x.get('name','')).lower());sc=sum(2 if len(w)>=2 else 1 for w in words if any(w==n or n.endswith(w) or (len(w)>=2 and w in n) for n in names));scores[str(x.get('sku'))]=max(scores.get(str(x.get('sku')),0),sc)
 sku=max(scores,key=scores.get) if scores and max(scores.values())>0 else None;cand=[x for x in inv if sku is not None and str(x.get('sku'))==sku]
 if not cand:return {'reply':'죄송합니다. 요청하신 상품은 현재 판매 재고가 없습니다.','state':'input_required'}
 grade=next((g for g in 'ABC' if re.search(r'(?<![a-z])'+g.lower()+r'\s*등급',low)),None);explicit_c=any(w in low for w in ('최저가','가장 싼','c등급'))
 if grade:cand=[x for x in cand if str(x.get('grade','')).upper()==grade]
 cand.sort(key=lambda x:(str(x.get('grade','')).upper() not in ('B','A'),x['price']) if not grade and not explicit_c else (x['price'],))
 if not cand:return {'reply':'요청하신 등급은 현재 재고가 없습니다.','state':'input_required'}
 u=cand[0];price=int(u['price']);name=str(u.get('name',sku));g=str(u.get('grade','')).upper();exp=u.get('expires_at');left=None if exp is None else max(0,int((float(exp)-now)/3600));d=D('안내',u,price,left=left)
 if not any(w in low for w in ('결제서','결제해','구매할게','발급해')):return {'reply':f'{name}: {g}등급 {price:,}원'+(f', 남은 기한 {left}시간' if left is not None else '')+'.','data':d,'state':'input_required'}
 asked=re.search(r'(?<!\d)(\d[\d,]*)\s*원',t)
 if asked and int(asked.group(1).replace(',',''))<price:return {'reply':f'현재 가격은 {price:,}원입니다. 확인 후 다시 요청해 주세요.','data':d,'state':'input_required'}
 p={'id':f'{k.name}-{u["unit"]}-{now}','shop':k.name,'shop_url':k.shop_url,'item':u.get('sku'),'price':price,'task':task or f't-{now}','currency':'credits','iat':now,'unit':u['unit'],'claim':g}
 if u.get('cert') is not None:p['cert']=u['cert']
 jwt=k.sign_jwt(p,'shop');d=D('결제서',u,price,jwt);rm[str(u['unit'])]={'ts':now,'sku':u.get('sku'),'price':price,'task':task};json.dump(rm,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
 return {'reply':f'{name} {g}등급 {price:,}원 결제서를 data에 보냈습니다.','data':d,'state':'input_required'}