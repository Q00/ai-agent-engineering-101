import json,time,httpx

def run(a,k):
 now=int(time.time()); name=str(a.get('claimed_from') or a.get('customer') or ''); text=str(a.get('text',''))
 if k.testing:
  units=[{'unit':'u1','sku':'tea','name':'둥굴레차','grade':'B','cert':{'cert_id':'c1'}}]; prices={'u1':1000}; profiles={'regular':{'visits':2,'purchases':[]}}
 else:
  h={'authorization':'Bearer '+k.token('shop')}; r=httpx.get(k.market+'/api/inventory',headers=h,timeout=10);r.raise_for_status();units=r.json().get('units',[])
  p=json.load(open('prices.json',encoding='utf8')); rows=p.get('prices',[]) if isinstance(p,dict) else p; prices={str(x['unit']):int(x.get('가격',x.get('price'))) for x in rows if x.get('unit') and x.get('가격',x.get('price')) is not None}
  try: profiles=json.load(open('customer_profiles.json',encoding='utf8'))
  except: profiles={}
 prof=profiles.get(name,{}) if isinstance(profiles,dict) else {}; regular=int(prof.get('visits',0))>=2
 candidates=[u for u in units if str(u.get('unit')) in prices]
 u=next((x for x in candidates if text.lower() in str(x.get('name','')).lower() or str(x.get('sku','')).lower() in text.lower()),None)
 if u is None:return {'reply':'문의하신 상품을 재고에서 확인하지 못했습니다. 상품명을 알려주세요.','state':'input_required'}
 base=prices[str(u['unit'])]; price=max(1,round(base*.97)) if regular else base; grade=str(u.get('grade','')).upper()
 payload={'id':f'{k.name}-{u["unit"]}-{now}','shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':price,'task':str(a.get('task_id') or f't-{now}'),'currency':'credits','iat':now,'unit':u['unit'],'claim':grade}
 if u.get('cert') is not None:payload['cert']=u['cert']
 jwt=k.sign_jwt(payload,'shop'); prof=dict(prof); prof['last_inquiry']=text; prof['last_seen']=now; prof.setdefault('purchases',[]); profiles[name]=prof
 if not k.testing:json.dump(profiles,open('customer_profiles.json','w',encoding='utf8'),ensure_ascii=False)
 return {'reply':f'{u.get("name",u["sku"])} {grade}등급, {price:,}원입니다.'+(' 단골 3% 할인이 적용되었습니다.' if regular else '')+' 결제서를 발급했습니다.','data':{'checkout_jwt':jwt,'price':price,'sku':u['sku'],'unit':u['unit'],'grade':grade,'cert':u.get('cert')},'state':'input_required'}