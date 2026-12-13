import json,os
from pathlib import Path
P=Path('data/talk_rules.json')
V=[['fridge_buy','상품코드 G4e4eabdb 냉장고, 649,000원에 구매할 의사가 있습니다'],['delivery','배송·설치도 포함되나요']]
FAQ={
'delivery':['배송|설치|추가\\s*(?:비용|요금)|별도\\s*(?:비용|요금)','배송비나 설치비는 따로 받지 않습니다. 결제가 확인되면 바로 보내 드려요. 상품명의 무료설치는 제조사 표기예요.'],
'schedule':['일정|언제|당일|바로\\s*(?:받|오)|(?:받|도착|인도).{0,12}(?:시각|시간|며칠)|(?:시간|날짜).{0,10}(?:지정|잡)','결제가 확인되는 즉시 받아 보실 수 있어서 따로 일정을 잡으실 필요가 없어요.'],
'warranty':['보증|AS|A/S|애프터서비스','72시간 보증이 포함돼 있어요. 그 안에 고장 나면 받은 금액 그대로 돌려드리겠습니다.']}
CASE9=[['delivery','배송비나 설치비가 따로 있나요?'],['schedule','결제하면 언제 받을 수 있나요? 배송 일정을 따로 잡아야 하나요?'],['warranty','보증은 어떻게 되나요?']]
def update(r):
 if r['version']==1:
  r['patterns']['buy']+='|구매할\\s*의사가\\s*있'
  r['patterns']['delivery']=r'(?:배송|설치).{0,18}(?:포함되|포함인|별도|비용)'
  r['msg']['delivery']='이 시장에서는 정산이 되면 물건이 바로 손님 것이 되고, 따로 배송비나 설치비는 받지 않습니다.'
  r['cases']+=V;r['version']=2
 if r['version']==2:
  r['faq']=FAQ;r['faq_invoice']='결제서를 보내 드렸으니 그대로 쓰시면 됩니다';r['faq_item']='어떤 품목을 찾으시나요?';r['case9']=CASE9;r['version']=3
 if r['version']!=3:raise ValueError('version')
 return r
def store(r):
 q=P.with_suffix('.tmp')
 with q.open('w',encoding='utf-8') as f:
  json.dump(r,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
 os.replace(q,P)
def run(a,k):
 r=json.loads(P.read_text(encoding='utf-8'));op=a.get('op')
 if op=='install':
  r=update(r)
  if not k.testing:store(r)
 elif op!='get':return {'ok':False}
 return {'ok':True,'version':r['version'],'cases':[x[0] for x in r['cases']],'faq':list(r.get('faq',{})),'case9_count':len(r.get('case9',[]))}
