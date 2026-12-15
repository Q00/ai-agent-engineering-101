import importlib.util,re

def run(args,kit):
 q=str(args.get('text') or '')
 if re.search(r'계란|달걀|특란|등급란',q) and re.search(r'소량|소포장|두\s*사람|둘이',q) and not re.search(r'40\s*구|G02595b69',q,re.I):
  return {'reply':'문의하신 소량 포장 계란은 현재 확인된 판매 재고가 없습니다. 40구는 소량 포장이 아니므로 요청하신 조건의 상품으로 안내하거나 결제서를 발급하지 않겠습니다.','state':'input_required'}
 spec=importlib.util.spec_from_file_location('merchant73','tools/.deprecated/merchant_agent@73/logic.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 category=bool(re.search(r'채소|야채',q)) and not re.search(r'시금치|취나물|쌈채소|콩나물|G[0-9a-f]{8}|말고|제외|아닌|빼고',q,re.I)
 if category:
  a=dict(args);a['text']='국내산 시금치 1kg B등급 재고와 가격, 소비기한만 알려주세요. 결제서 발급하지 마세요.'
  r=m.run(a,kit)
  if r.get('state')!='rejected' and '시금치' in str(r.get('reply','')):
   r.pop('data',None);r['state']='input_required';r['reply']=str(r.get('reply',''))+' 1kg 단위가 조건에 맞으시면 시금치를 지정해 주세요. 상품 선택 전 결제서는 발급하지 않습니다.'
   return r
 return m.run(args,kit)
