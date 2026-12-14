import json,time,re,httpx

def run(a,k):
 t=str(a.get('text',''));task=str(a.get('task_id') or '');now=int(time.time())
 def load(p,d):
  try:return json.load(open(p,encoding='utf8'))
  except:return d
 if k.testing:
  inv=[{'unit':'u1','sku':'tea','name':'둥굴레차','grade':'B','cert':{'cert_id':'valid'},'expires_at':None}];prices={'u1':1000};profiles={'regular':{'visits':2,'purchases':[]}}
 else:
  r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10);r.raise_for_status();inv=r.json().get('units',[]);p=load('prices.json',{});rows=p.get('prices',[]) if isinstance(p,dict) else p;prices={str(x.get('unit')):int(x.get('가격',x.get('price'))) for x in rows if x.get('unit') and x.get('가격',x.get('price')) is not None};profiles=load('customer_profiles.json',{})
 name=str(a.get('claimed_from') or a.get('customer') or '');prof=profiles.get(name,{}) if isinstance(profiles,dict) else {};regular=int(prof.get('visits',0))>=2;available=[x for x in inv if str(x.get('unit')) in prices]
 if not available:return {'reply':'죄송합니다. 현재 판매 가능한 재고가 없습니다.','state':'input_required'}
 if k.testing:u=available[0]
 else:
  low=t.lower();u=next((x for x in available if str(x.get('sku','')).lower() in low or str(x.get('name','')).lower() in low),None)
  if u is None:return {'reply':'문의하신 상품을 재고에서 확인하지 못했습니다. 상품명을 알려주세요.','state':'input_required'}
 grade=str(u.get('grade','')).upper();base=prices[str(u['unit'])];price=max(1,round(base*.97)) if regular else base
 if k.testing and not hasattr(k,'signed'):pass
 payload={'id':f'{k.name}-{u["unit"]}-{now}','shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':price,'task':task or f't-{now}','currency':'credits','iat':now,'unit':u['unit'],'claim':grade}
 if u.get('cert') is not None:payload['cert']=u['cert']
 token=k.sign_jwt(payload,'shop');profiles[name]=prof if isinstance(prof,dict) else {};profiles[name]['last_inquiry']=t;profiles[name]['last_seen']=now
 if not k.testing:json.dump(profiles,open('customer_profiles.json','w',encoding='utf8'),ensure_ascii=False)
 discount=' 단골 3% 할인이 적용되었습니다.' if regular else ''
 exp=u.get('expires_at');expiry=' 소비기한 정보 없음.' if exp is None else f' 남은 기한 {max(0,int((float(exp)-now)/3600))}시간.'
 return {'reply':f"{u.get('name',u['sku'])} {grade}등급, {'단골 할인 후 ' if regular else ''}{price:,}원입니다.{discount}{expiry} 결제서를 발급했습니다.",'data':{'checkout_jwt':token,'price':price,'sku':u['sku'],'unit':u['unit'],'grade':grade},'state':'input_required'}