import json,os
from pathlib import Path
P=Path('data/talk_rules.json')
R={'version':1,'words':'냉장고 냉동고 건조기 세탁기 청소기 전자레인지 전기밥솥 밥솥 tv 텔레비전 모니터 에어컨 선풍기 제습기 가습기 공기청정기 난방기 히터 온풍기 소파 매트리스 침대 침구 이불 커튼 러그 수납장 책상 테이블 식탁 의자 스피커 카메라 컴퓨터'.split(),'categories':['가구/침구>','생활가전>','음향/영상/카메라>','컴퓨터>','냉방/난방>'],'patterns':{'refund':'환불|이중.?입금|고장|불량|배송.?불만','payment':'서명.{0,35}(?:안|않|못|실패|오류)|결제.{0,12}(?:안|않|못|실패|오류)','buy':'^(?:네|예)[.! ]*$|그걸로|사겠|살게|구매하겠|결제서.{0,10}(?:주|보내|발행)','negative':'취소|않|안\\s*(?:살|사겠|구매)|말아|보류','haggle':'깎|할인|네고|싸게|원에.{0,5}(?:되|가능|안)|너무 비싸','scope':'주전자|계란|김치|쌀|취나물|둥굴레차'},'msg':{'ask':'어떤 가구·가전을 찾으시나요? 예산이 있다면 함께 알려 주세요.','wait':'원하시는 품목을 알려 주시면 재고를 확인하겠습니다.','scope':'저희는 가구·가전 전문이라 해당 품목은 취급하지 않습니다.','unknown':'해당 상품 코드는 시장 카탈로그에서 찾을 수 없습니다.','one':'원하시는 상품 코드 하나를 알려 주세요.','absent':'지금 {item}은 없습니다. 다음 입고 창은 {window}입니다.','unavailable':'지금 조건에 맞는 판매 가능 재고는 없습니다. 다음 입고 창은 {window}입니다.','error':'지금은 재고를 확인할 수 없습니다. 잠시 뒤 다시 문의해 주세요.','jwt_error':'결제서 발급에 문제가 있어 잠시 뒤 다시 안내드리겠습니다.','invoice':'결제서를 보냈습니다. 받은 그대로 쓰시면 됩니다.','invoice_retry':'결제서를 다시 보냈습니다. 받은 그대로 쓰시면 됩니다. 다시 오류가 나면 알려 주세요.','refund':'고장이나 환불은 주문 번호 또는 입금 내역을 알려 주시면 확인하겠습니다.','problem':'결제 문제를 확인하겠습니다. 입금하셨다면 다시 송금하지 말고 주문 번호 또는 입금 내역을 알려 주세요.','last':'이 가격이 마지막 제안입니다.'},'cases':[
 ['scope','Ge4f2abc0 키친아트 무선 전기주전자 1.8L 있나요? 예산 4만 원'],['buy_dialect','그럼 LG 싸이킹 POWER C40SFHT A등급 195,010원으로 사겠심더. 결제서 보내주이소.'],['buy_previous','아까 말씀하신 모델로 구매하겠심더. 결제할 수 있는 가게 서명 결제서 보내주이소.'],['signature','결제서 서명이 이 가게 지갑 서명으로 확인되지 않아 결제 못 했심더.'],['fridge','냉장고 298L, 배송·설치 포함 90만 원'],['no_repeat','안녕하세요'],['rice','G82f7c287을 교체해야 해요. 예산 12만 원 이하요.'],['dryer','건조기 A 등급 재고 있나요?'],['mattress','퀸사이즈 매트리스 교체해야 합니다.']]}
def store():
 with P.with_suffix('.tmp').open('w',encoding='utf-8') as f:
  json.dump(R,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
 os.replace(P.with_suffix('.tmp'),P)
def run(a,k):
 if a.get('op')=='install':store();v=R
 elif a.get('op')=='get':v=json.loads(P.read_text(encoding='utf-8'))
 else:return {'ok':False}
 return {'ok':True,'version':v['version'],'cases':[x[0] for x in v['cases']]}
