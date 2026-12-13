import json,os
from pathlib import Path
P=Path('data/talk_rules.json')
V=[['fridge_buy','상품코드 G4e4eabdb 냉장고, 649,000원에 구매할 의사가 있습니다'],['delivery','배송·설치도 포함되나요']]
def update(r):
 if r['version']==1:
  r['patterns']['buy']+='|구매할\\s*의사가\\s*있'
  r['patterns']['delivery']=r'(?:배송|설치).{0,18}(?:포함되|포함인|별도|비용)'
  r['msg']['delivery']='이 시장에서는 정산이 되면 물건이 바로 손님 것이 되고, 따로 배송비나 설치비는 받지 않습니다.'
  r['cases']+=V;r['version']=2
 if r['version']!=2:raise ValueError('version')
 return r
def store(r):
 q=P.with_suffix('.tmp')
 with q.open('w',encoding='utf-8') as f:
  json.dump(r,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
 os.replace(q,P)
def run(a,k):
 r=json.loads(P.read_text(encoding='utf-8'));op=a.get('op')
 if op=='install':store(update(r))
 elif op!='get':return {'ok':False}
 return {'ok':True,'version':r['version'],'cases':[x[0] for x in r['cases']]}
