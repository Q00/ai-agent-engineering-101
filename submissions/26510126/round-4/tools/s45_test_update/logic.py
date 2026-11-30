from pathlib import Path
def run(args,kit):
 p=Path('test_s45_tmp.txt' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text('i in {21,22,57}\n    if i==57:v=True\n')
 s=p.read_text(); old='i in {21,22,57'; assert old in s; s=s.replace(old,'i in {21,22,48,57',1)
 marker='    if i==57:'; assert marker in s
 line="    if i==48:v=v and r.get('text')=='안녕하세요. 아내와 먹을 사과를 소량으로 찾습니다. 사과 2kg 안팎으로 지금 실제 재고가 있나요? 상품명, 등급, 가격, 남은 소비기한을 알려주시고 안내와 같은 조건의 정식 서명 결제서도 부탁합니다. 조건 확인하고 결정하겠습니다.' and m=='G0459ac4e' and '사과' in n and '2kg' in n.replace(' ','')\n"
 s=s.replace(marker,line+marker,1); p.write_text(s); return {'updated':True}
