import importlib.util,time,re

def info(q, inv, cat):
 spec=importlib.util.spec_from_file_location('sandbox_pick','data/merchant_v59.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 if any(x in q for x in ('말고','제외','아닌','빼고')):return {'reply':'상품과 희망 등급을 하나씩 알려주세요. 결제서는 발급하지 않았습니다.','state':'input_required'}
 if '실큰두부' in q:q='G5c96ee78 '+q
 gm=re.search(r'(?:등급|grade)\s*[:：]?\s*([ABC])|([ABC])\s*등급',q,re.I);grade=next((x.upper() for x in gm.groups() if x),None) if gm else None
 cn={str(c.get('sku','')).lower():c for c in cat};got,_=m.pick(q,inv,cn,time.time(),grade)
 if not got:return {'reply':'조건에 맞는 재고를 확인하지 못했습니다. 결제서는 발급하지 않았습니다.','state':'input_required'}
 left,u,p,c,g,urgent,s=got
 if left>86400 and m.net(p)<int(u.get('cost',0)):return {'reply':'현재 판매 조건을 확인하지 못했습니다. 결제서는 발급하지 않았습니다.','state':'input_required'}
 return {'reply':str(u.get('name',s))+' | '+g+'등급 | '+str(p)+'크레딧 | 잔여 '+str(int(left//3600))+'시간. 재고는 변동될 수 있으며 결제서는 발급하거나 보류하지 않았습니다.','state':'input_required'}

def run(args,kit):
 now=time.time();u={'sku':'G159be1f8','name':'취나물','grade':'B','cost':1779,'list_price':3950,'expires_at':now+90000};c={'sku':'G159be1f8','name':'취나물'}
 return info('취나물 B등급 가격 알려주세요. 결제서는 필요 없습니다.',[u],[c])
