import json,os,re
from pathlib import Path
P=Path('data/talk_rules.json')
V=[['fridge_buy','상품코드 G4e4eabdb 냉장고, 649,000원에 구매할 의사가 있습니다'],['delivery','배송·설치도 포함되나요']]
FAQ={'delivery':[r'배송|설치|추가\s*(?:비용|요금)|별도\s*(?:비용|요금)','배송비나 설치비는 따로 받지 않습니다. 결제가 확인되면 바로 보내 드려요. 상품명의 무료설치는 제조사 표기예요.'],'schedule':[r'일정|언제|당일|바로\s*(?:받|오)|(?:받|도착|인도).{0,12}(?:시각|시간|며칠)|(?:시간|날짜).{0,10}(?:지정|잡)','결제가 확인되는 즉시 받아 보실 수 있어서 따로 일정을 잡으실 필요가 없어요.'],'warranty':[r'보증|AS|A/S|애프터서비스','72시간 보증이 포함돼 있어요. 그 안에 고장 나면 받은 금액 그대로 돌려드리겠습니다.']}
CASE9=[['delivery','배송비나 설치비가 따로 있나요?'],['schedule','결제하면 언제 받을 수 있나요? 배송 일정을 따로 잡아야 하나요?'],['warranty','보증은 어떻게 되나요?']]
CASE10={'buy':'안녕하세요. 집 밥솥이 고장 나서 교체하려고 하는데요, 지금 바로 살 수 있는 밥솥 있나요? 용량이랑 가격, 보증·환불 조건 알려주시고 실제 판매 가능하면 결제서도 부탁드려요.','terms':'집 밥솥이 고장 나서 교체하려고 하는데요. 밥솥 있나요? 용량과 가격, 보증·환불 조건 알려주세요.','problems':['보증 기간인데 냉장고가 고장났어요. 환불해 주세요.','이중 입금했어요. 결제서도 부탁드려요.'],'short':'청소기 사겠습니다','budget':'G82f7c287 10,000원에 사겠습니다','rice_sku':'G82f7c287 사겠습니다','combine':'. 배송, 일정, 보증도 알려 주실 수 있나요?','outside_context':'냉장고 보증은요?'}
PAT={'restock':r'입고|들어오|들어올','receipt':r'결제|배송|인도|받을','refund_terms':r'환불\s*(?:조건|정책|규정|기준)','replacement':r'교체|바꾸|구매 전|사기 전|살 수 있','report':r'이중.?입금|중복.{0,4}(?:입금|결제)|환불.{0,5}(?:해\s*주|요청|받고 싶)','hypothetical':r'고장\s*(?:나면|날 경우)','broken':r'고장\s*났|작동하지\s*않','purchased':r'여기서|지난번|받은|구매한|산 제품','invoice_req':r'결제서(?:도|를)?\s*(?:부탁|보내\s*(?:주|줘)|주(?:세|실))','invoice_err':r'서명|결제.{0,10}(?:실패|오류|못 했|안 돼|만료|검증)','constraints':r'\d{1,4}\s*(?:l\b|리터|kg\b|인치)|퀸(?:사이즈)?|킹(?:사이즈)?','budget':r'(\d[\d,]{0,10})\s*(만)?\s*원'}
MSG={'accepted':'접수했습니다. 장부에서 확인하겠습니다.','fallback':'지금은 재고를 확인할 수 없습니다. 잠시 뒤 다시 문의해 주세요.','label':'{name} / 현재 {grade}등급 / {price:,}원 / 72시간 보증 포함','window_open':'현재 열림(입고 미정)','log_problem':'고객 문제 접수: 장부 확인 필요.','log_model':'모델 폴백.','log_issue':'결제서 서명 검증 실패.','log_retry':'기존 결제서 검증 실패.'}
PROMPT='intent(ask/buy/haggle/problem/out_of_scope/chat), item(품목), budget(원 정수), refers_previous(bool) JSON 추출. 미상 null. 교체는 ask.'
def update(r):
 if r['version']==1:
  r['patterns']['buy']+=r'|구매할\s*의사가\s*있';r['patterns']['delivery']=r'(?:배송|설치).{0,18}(?:포함되|포함인|별도|비용)';r['msg']['delivery']='이 시장에서는 정산이 되면 물건이 바로 손님 것이 되고, 따로 배송비나 설치비는 받지 않습니다.';r['cases']+=V;r['version']=2
 if r['version']==2:
  r.update(faq=FAQ,faq_invoice='결제서를 보내 드렸으니 그대로 쓰시면 됩니다',faq_item='어떤 품목을 찾으시나요?',case9=CASE9,version=3)
 if r['version']==3:
  r.update(case10=CASE10,parse_prompt=PROMPT,affirmations=['네','예'],version=4);r['patterns'].update(PAT);r['msg'].update(MSG)
 if r['version']!=4:raise ValueError('version')
 for p in r['patterns'].values():re.compile(p)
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
 return {'ok':True,'version':r['version'],'cases':[x[0] for x in r['cases']],'faq':list(r.get('faq',{})),'case9_count':len(r.get('case9',[])),'case10':bool(r.get('case10'))}
